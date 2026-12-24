#!/usr/bin/env python3
"""Collect live quota evidence from a student VM or namespace."""
import argparse
import getpass
from html.parser import HTMLParser
import http.cookiejar
import json
import math
import os
from pathlib import Path
import ssl
import subprocess
import threading
import time
import urllib.parse
import urllib.request


class CSRF(HTMLParser):
    token = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == 'input' and fields.get('name') == 'csrf':
            self.token = fields.get('value')


def transfer(args, evidence, phase, duration):
    command = ['iperf3', '-c', args.endpoint, '-p', str(args.port), '-t', str(duration),
               '-i', '1', '--connect-timeout', '3000', '-J']
    if args.reverse:
        command.append('-R')
    attempt = {'phase': phase, 'command': command}
    evidence['iperf'].append(attempt)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=duration + 20,
                                env={**os.environ, 'LC_ALL': 'C'})
    except subprocess.TimeoutExpired as exc:
        attempt['process_timeout'] = True
        if exc.stdout:
            attempt['stdout'] = exc.stdout.decode(errors='replace')
        return attempt
    attempt.update(returncode=result.returncode, stderr=result.stderr)
    try:
        output = json.loads(result.stdout)
    except ValueError:
        attempt['stdout'] = result.stdout
    else:
        if isinstance(output, dict):
            attempt['result'] = output
    return attempt


def receive_rate(attempt):
    output = attempt.get('result', {})
    if attempt.get('returncode') != 0 or output.get('error'):
        raise ValueError(f"{attempt['phase']} iperf3 transfer failed. Review the recorded result.")
    rate = output.get('end', {}).get('sum_received', {}).get('bits_per_second')
    if type(rate) not in (float, int) or not math.isfinite(rate) or rate <= 0:
        raise ValueError(f"{attempt['phase']} iperf3 result has no positive receiver throughput.")
    return rate / 1e6


def connection_timed_out(attempt):
    error = attempt.get('result', {}).get('error', '')
    return (attempt.get('returncode', 0) > 0 and isinstance(error, str)
            and error.lower().startswith('unable to connect to server')
            and 'timed out' in error.lower())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', required=True, help='iperf3 server beyond the configured WAN')
    parser.add_argument('--port', type=int, default=5201)
    parser.add_argument('--username', required=True)
    parser.add_argument('--ca', required=True)
    parser.add_argument('--url', default='https://portal.campus.test')
    parser.add_argument('--output', default='live-evidence.json')
    parser.add_argument('--policy', choices=['block', 'throttle'], required=True)
    parser.add_argument('--normal-mbps', type=float, default=5)
    parser.add_argument('--throttle-mbps', type=float, default=.5)
    parser.add_argument('--seconds', type=int, default=100)
    parser.add_argument('--reverse', action='store_true', help='Measure downloads. Default measures uploads.')
    args = parser.parse_args()
    portal = urllib.parse.urlsplit(args.url)
    if portal.scheme != 'https' or not portal.hostname:
        parser.error('--url must be an HTTPS portal URL')
    if not 1 <= args.port <= 65535 or args.seconds <= 0:
        parser.error('Use a valid TCP port and a positive transfer duration')
    if any(not math.isfinite(rate) or rate <= 0 for rate in (args.normal_mbps, args.throttle_mbps)):
        parser.error('Use positive, finite expected rates')
    if args.policy == 'throttle' and args.throttle_mbps >= args.normal_mbps:
        parser.error('The throttle rate must be below the normal rate')

    direction = 'download' if args.reverse else 'upload'
    evidence = dict(endpoint=args.endpoint, port=args.port, policy=args.policy, direction=direction,
                    samples=[], checks={}, iperf=[])
    checks = evidence['checks']
    stop = threading.Event()
    thread = None
    base_url = args.url.rstrip('/')
    result = 1
    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=args.ca)),
        )

        def sample():
            with opener.open(base_url + '/api/live', timeout=5) as response:
                data = json.load(response)
            evidence['samples'].append(data)
            return data

        def poll():
            while not stop.wait(1):
                try:
                    sample()
                except (OSError, ValueError) as exc:
                    evidence['samples'].append({'at': time.time(), 'error': str(exc)})

        login_url = base_url + '/student/login'
        form = CSRF()
        with opener.open(login_url, timeout=10) as response:
            form.feed(response.read().decode())
        if not form.token:
            raise ValueError('No CSRF token returned')
        body = urllib.parse.urlencode(dict(csrf=form.token, username=args.username,
                                          password=getpass.getpass('Student password: '))).encode()
        with opener.open(login_url, data=body, timeout=15) as response:
            if urllib.parse.urlsplit(response.url).path != '/student/dashboard':
                raise ValueError('Student login failed')

        first = sample()
        if not first['available'] or len(first['clients']) != 1 or first['clients'][0]['status'] != 'authorized':
            raise ValueError('Start with an authorized student session and fresh accounting.')
        initial = first['clients'][0]
        if initial['policy'] != args.policy:
            raise ValueError('The selected policy does not match the student plan.')
        thread = threading.Thread(target=poll, daemon=True)
        thread.start()
        baseline = receive_rate(transfer(args, evidence, 'baseline', 8))
        checks['normal_throughput_mbps'] = baseline
        if not args.normal_mbps * .55 < baseline < args.normal_mbps * 1.4:
            raise ValueError('Normal throughput is outside tolerance. Check the plan and starting quota.')

        # The iperf server handles one test per port. Allow its baseline
        # control connection to finish before starting the next transfer.
        time.sleep(1)
        trigger = transfer(args, evidence, 'quota transfer', args.seconds)
        time.sleep(3)
        stop.set()
        thread.join()
        last = sample()
        expected = 'quota_exhausted' if args.policy == 'block' else 'throttled'
        if (not last['available'] or len(last['clients']) != 1
                or last['clients'][0]['id'] != initial['id'] or last['clients'][0]['status'] != expected):
            detail = trigger.get('result', {}).get('error')
            message = 'The same session did not report the expected quota state with fresh accounting.'
            raise ValueError(f'{message} Transfer error: {detail}' if detail else message)
        final = last['clients'][0]
        checks['direction_bytes_increased'] = final[direction] > initial[direction]
        if not checks['direction_bytes_increased']:
            raise ValueError(f'Recorded {direction} bytes did not increase.')

        if args.policy == 'throttle':
            receive_rate(trigger)
            rate = receive_rate(transfer(args, evidence, 'throttled', 15))
            checks['throttled_throughput_mbps'] = rate
            if not args.throttle_mbps * .5 < rate < args.throttle_mbps * 1.5:
                raise ValueError('Throttled throughput is outside tolerance.')
            checks['acceptance'] = 'PASS'
            result = 0
        else:
            blocked = transfer(args, evidence, 'post-block connection', 4)
            if not connection_timed_out(blocked):
                raise ValueError('The fresh connection did not show a clear iperf3 connection timeout.')
            checks['acceptance'] = 'REVIEW_REQUIRED'
            checks['reason'] = 'Confirm that Student B can still transfer to the same endpoint and that Student A’s existing transfer stopped.'
            result = 2
    except (OSError, ValueError, KeyError, TypeError, KeyboardInterrupt) as exc:
        checks.update(acceptance='FAIL', reason=str(exc) or 'Interrupted')
    finally:
        stop.set()
        if thread is not None:
            thread.join()
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(evidence, indent=2), encoding='utf-8')
        print(f"{checks.get('acceptance', 'FAIL')}. Evidence written to {output}.")
        if 'reason' in checks:
            print(checks['reason'])
    return result


if __name__ == '__main__':
    raise SystemExit(main())
