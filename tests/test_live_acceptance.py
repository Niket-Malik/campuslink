import importlib.util
import io
import json
from pathlib import Path
import sys

import pytest


@pytest.fixture
def runner():
    path = Path(__file__).resolve().parents[1] / 'scripts' / 'live-acceptance.py'
    spec = importlib.util.spec_from_file_location('live_acceptance', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def completed(mbps):
    return {'returncode': 0, 'result': {'end': {'sum_received': {'bits_per_second': mbps * 1e6}}}}


CONNECT_TIMEOUT = {'returncode': 1, 'result': {'error': 'unable to connect to server: Connection timed out'}}
UBUNTU_CONNECT_TIMEOUT = {'returncode': 1, 'result': {'error': 'unable to connect to server - server may have stopped running or use a different port, firewall issue, etc.: Connection timed out'}}


@pytest.mark.parametrize(('policy', 'final_attempt', 'status', 'exit_code'), [
    ('block', CONNECT_TIMEOUT, 'REVIEW_REQUIRED', 2),
    ('block', UBUNTU_CONNECT_TIMEOUT, 'REVIEW_REQUIRED', 2),
    ('block', {'process_timeout': True}, 'FAIL', 1),
    ('block', {'returncode': 1, 'stdout': 'Invalid JSON'}, 'FAIL', 1),
    ('block', completed(5), 'FAIL', 1),
    ('throttle', completed(.5), 'PASS', 0),
    ('throttle', completed(5), 'FAIL', 1),
])
def test_acceptance_outcomes(runner, tmp_path, monkeypatch, policy, final_attempt, status, exit_code):
    evidence = tmp_path / 'evidence.json'
    monkeypatch.setattr(sys, 'argv', [
        'live-acceptance.py', '--ca', 'fixture-ca.crt', '--username', 'student-fixture',
        '--endpoint', '192.0.2.2', '--policy', policy, '--output', str(evidence),
    ])
    terminal = 'quota_exhausted' if policy == 'block' else 'throttled'
    sessions = iter([
        {'id': 1, 'status': 'authorized', 'policy': policy, 'upload': 0},
        {'id': 1, 'status': terminal, 'policy': policy, 'upload': 21000000},
    ])

    class Opener:
        def open(self, url, data=None, timeout=None):
            if url.endswith('/api/live'):
                return io.BytesIO(json.dumps({'available': True, 'clients': [next(sessions)]}).encode())
            if data is None:
                return io.BytesIO(b'<input name="csrf" value="fixture">')
            response = io.BytesIO()
            response.url = 'https://portal.campus.test/student/dashboard'
            return response

    monkeypatch.setattr(runner.urllib.request, 'build_opener', lambda *args: Opener())
    monkeypatch.setattr(runner.ssl, 'create_default_context', lambda **kwargs: object())
    monkeypatch.setattr(runner.getpass, 'getpass', lambda _: 'synthetic-test-password')
    monkeypatch.setattr(runner.time, 'sleep', lambda _: None)
    transfers = iter([completed(5), completed(3), final_attempt])
    monkeypatch.setattr(runner, 'transfer', lambda *args: next(transfers))

    assert runner.main() == exit_code
    saved = evidence.read_text(encoding='utf-8')
    assert json.loads(saved)['checks']['acceptance'] == status
    assert 'synthetic-test-password' not in saved
