# Teacher demonstration: 10–15 minutes

## Prepare before class

Use the isolated lab only. Follow INSTALLATION, trust the lab CA, create an administrator and two students, and complete the live acceptance run below. Start the gateway before students; keep Windows administrator dashboard and student browsers visible side by side. Confirm that the Windows phone hotspot/Wi-Fi uplink works through VirtualBox NAT. Students must have only the Internal Network adapter.

Use a fresh demonstration user so prior traffic does not exhaust the quota before class. Create a plan in Admin → Internet plans:

- **Live demo:** normal download/upload 5000 Kbps, quota 20 MB, daily UTC, policy throttle, throttle download/upload 500 Kbps.
- **Student B:** 10000 Kbps down, 5000 Kbps up, larger quota.
- For the block demonstration, use a second fresh student/plan with the same 20 MB quota and block policy. Account for both iperf traffic directions and ACKs; a speed test consumes quota too.

Set up an iperf3 server **beyond the gateway WAN**. An iperf server on 10.20.30.1 is local input traffic and cannot validate Internet forwarding, quotas or WAN shaping. Use the controlled offline endpoint at 192.0.2.2 (`offline-endpoint.sh`, configure WAN=cp-wan) for reproducible tests. For real Internet demonstrations, use an authorized upstream iperf server; do not assume third-party public servers are available. Run two listening ports (5201, 5202) for two independent simultaneous clients.

## 1. Network authentication — 2 minutes

1. Student A: show DHCP address, `ip route`, DNS lookup of `portal.campus.test`.
2. Before login, `curl --connect-timeout 5 https://example.com` fails. `curl -I http://example.com` returns a redirect to the HTTPS portal. Local HTTPS portal works with the trusted CA.
3. Open the student URL. Try an incorrect password; show the clear error. Enter correct assigned credentials.
4. Open a real website; Internet works. Explain the IP/MAC authorization set and NAT.

## 2. Two independent students — 1 minute

Authenticate Student B in its own VM. Show the two rows and unique IP/MACs in Admin → Live sessions. Student A's assigned limits and quota differ from B's. Changing A's plan must not change B's classes/counters. Use independent browser profiles for the Windows admin and any other login; signing in again as the same user replaces that user's prior session.

![Administrator student directory with independent accounts, plan assignments and recorded usage](docs/screenshots/student-management.png)

*Use the directory to introduce student account management and compare plan assignments before viewing active sessions.*

## 3. Live Internet consumption and rates — 3 minutes

Keep Student A's dashboard open. Start a genuine file download in that VM (a known Ubuntu ISO over HTTPS is suitable; ensure enough quota for the intended sequence). Watch measured download Mbps, measured upload Mbps from ACKs, consumed MB, remaining MB and the charts update about once per second. The assigned ceiling appears separately. Caching can reduce network traffic: a cached page is not evidence of fresh Internet usage. A browser service worker or local file is not a bandwidth test.

![Student B dashboard showing assigned plan ceilings, quota allowance and active connection details](docs/screenshots/student-dashboard-live.png)

*Example of the Campus Plus plan and its actual recorded usage. The capture illustrates the plan ceiling and quota interface. The VM MAC address has been redacted.*

At 20 MB, demonstrate automatic throttle: the student status becomes throttled, a warning shows the actual 0.5 Mbps selected limit, and the transfer continues more slowly. The admin live table updates independently. There is no fake increment control. Expect IP-byte totals to exceed application payload because headers and retransmissions count.

For block policy, repeat with a fresh quota user and genuine transfer. The active transfer stalls/fails and new external requests fail; the local portal stays reachable and shows `quota exhausted` without waiting for a reload. Demonstrate the audit event.

Quota enforcement normally happens at the next one-second worker cycle plus processing time. Brief overshoot is expected; record it as `final_consumed - quota`. Do not promise byte-perfect cutoff. During a controller/worker outage the authorization lease can take up to 20 seconds to expire.

## 4. Actual speed proof — 2 minutes

On Student A, against the authorized upstream server:

**Student A VM — Terminal**

```bash
iperf3 -c UPSTREAM_IP -p 5201 -t 15 -i 1       # upload
iperf3 -c UPSTREAM_IP -p 5201 -t 15 -i 1 -R    # download
```

Before quota exhaustion expect throughput around the configured ceiling, subject to TCP/IP overhead, WAN capacity, host load and token bucket bursts. After throttle expect approximately 0.5 Mbps for a 500 Kbps plan. Save `-J` output as evidence. To show the synopsis's 2 Mbps versus 10 Mbps comparison, temporarily assign matching plans with large quotas and run A/B simultaneously on ports 5201 and 5202. Repeat after a live plan change. Never claim nominal ceilings are measured results.

## 5. Administrator control — 2 minutes

Show user creation/editing, plan selection, live client usage, analytics with recorded bytes, session history, logs and service health. Terminate Student A's session. Verify both an **existing** transfer and a new Internet request stop while Student B remains connected. Show that admin login alone never creates a network policy.

## 6. Networking explanation — 2 minutes

On the gateway:

**Ubuntu gateway VM — Terminal**

```bash
sudo bash /opt/campus/scripts/check-network.sh
sudo nft list table inet campus
sudo tc -s class show dev enp0s8    # or cp-lan: download
sudo tc -s class show dev campus-wan    # upload; cp-wan for namespace topology
sudo tcpdump -ni enp0s8 host STUDENT_A_IP
```

Explain DHCP, DNS, TCP/IP, routes, NAT, nft tuple membership, the leased fail-closed policy and two-direction HTB. Show the real counter values and their independently changing directions. Show that no external TLS interception occurs. Use captures only on the isolated authorized lab.

## Automated live acceptance

Run **from the student VM**, or prefix with `sudo ip netns exec student-a`. Use a fresh 20 MB/5 Mbps/0.5 Mbps throttle plan:

**Student VM — Terminal**

```bash
python3 scripts/live-acceptance.py \
  --endpoint UPSTREAM_IP --port 5201 --username student-a \
  --ca /path/to/campus-ca.crt --policy throttle \
  --normal-mbps 5 --throttle-mbps .5 --seconds 100 --reverse \
  --output evidence/throttle-download.json
```

Repeat for upload (omit `--reverse`) with a fresh quota and run block mode with `--policy block`. The baseline itself consumes quota. Use a fresh student per run and choose a distinct evidence file for each direction and policy.

The tool saves iperf output and live API samples. A throttle run returns `PASS` (exit 0) when both throughput checks pass and the same session reports directional accounting and throttled status. A block run with the expected portal state and an iperf connection timeout returns `REVIEW_REQUIRED` (exit 2). Confirm Student A's existing transfer stopped and Student B can still transfer to the same endpoint. Save those observations alongside the runner output. Other failures exit 1 and retain diagnostic evidence.

## Internet-outage backup

For a separate controlled namespace deployment, use the upstream at 192.0.2.2 through cp-wan. Follow the namespace setup in INSTALLATION.md first. Start endpoint and client namespaces before installation as documented. Real packets still cross the forwarding chain and both shaping interfaces; DHCP, TLS login, accounting, throttle/block and admin termination can all be demonstrated without public Internet. Identify this demonstration as an **offline upstream proof**. The project owner has confirmed the public-Internet and browser workflows in the live multi-VM lab separately. If the hotspot is unavailable during a particular demonstration, report that run as offline.

Example expectations in this guide are instructional, not results measured on the author's laptop. Fill TESTING evidence with your own outputs.
