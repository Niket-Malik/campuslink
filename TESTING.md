# Verification status and test matrix

## Current status and evidence boundaries

The subsequent documentation review observed Student B authorized with live usage history and the Windows administrator interface reporting accounting online. The screenshot is an interface observation rather than an additional controlled throughput measurement.

| Source | Result |
| --- | --- |
| Automated regression | 52 tests passed on Windows with Python 3.12 and 3.14 in the recorded final run. No new suite was run for this documentation update. |
| Controlled Linux namespace run | Real DHCP, DNS, CAPPORT, IPv4 forwarding, two-client shaping, throttle, upload block and admin termination passed. Measured rates appear below. The guest also experienced soft lockups and an iperf crash. |
| Final project-owner manual live acceptance | **PASS — Manually Verified by Project Owner**. The owner confirms all previously outstanding application and networking functionality passed in the live VirtualBox lab, including both browser workflows, download quota enforcement, rollover, session management and gateway recovery. Additional per-case logs, captures and measurements were not supplied. |
| Recorded multi-VM connectivity | Student B received HTTP 200 from an HTTPS request to example.com. Windows received HTTP 200 from the gateway admin login endpoint. The gateway showed a DHCP WAN address and default route. |

The current functional acceptance is complete at the owner-reported level. **PASS — Manually Verified by Project Owner** identifies functionality confirmed by the owner in the final live test. Plain **PASS** denotes a previously recorded result in the relevant environment. Historical observations are retained in the second matrix. The owner report provides qualitative functional results. Exact throughput, quota overshoot, timing, packet-capture reconciliation and failure-recovery measurements require separate recorded evidence. No automated or live tests were repeated for this documentation update.

| Deployment | Readiness |
| --- | --- |
| Windows demonstration | Ready for local administrator workflows, supported by the recorded Windows regression and browser checks. |
| Linux gateway | Ready for the isolated VirtualBox demonstration following owner-reported functional acceptance and earlier controlled packet tests. |
| Project completeness | Implemented lab functionality accepted by the project owner. Suitable for a professional portfolio, with quantitative evidence boundaries and architectural limitations retained. |


## Application verification

The December 2026 Windows run exercised the portal with Python 3.12 and 3.14. See [VERIFICATION_REPORT.md](VERIFICATION_REPORT.md) for the browser, startup, and dependency checks. The suite calls the Flask application and uses a recording controller for policy assertions. Windows offline mode refuses student network authorization.

| Automated scope | Covered |
|---|---|
| Authentication | Valid/invalid student and admin, unknown user, role confusion, disabled accounts, expiration, logout |
| Security | CSRF refusal, IP binding, cooldown, IP attempt limit, headers, input rejection, foreign-key plan deletion protection |
| Admin | All seven pages render, user create/edit/reset, plan create/delete, live plan change, terminate |
| Accounting | Separate directional deltas, measured-rate calculation, no double counting, quota block and throttle |
| Persistence | New DB connection/worker restart, controller epoch reset, historical totals preserved |
| Isolation | Two students have independent totals and policies |
| Live API | Final quota state, stale rates unavailable, automatic polling does not extend idle timeout |
| Gateway contracts | Separate shaping directions, persistent named counter commands, cleanup, bounded input, no established-flow bypass |
| Acceptance runner | Fixture checks for valid throttling, incorrect rates, malformed iperf output, generic timeouts, and block observations that require an independent check |

Install `requirements-dev.txt` in a virtual environment. On Ubuntu run `bash scripts/run-tests.sh` with the environment active. On Windows run `.\.venv\Scripts\python.exe -m pytest -q` from the project root. Node and Bash syntax checks have no dependency on lab traffic.

### Implemented feature inventory and acceptance criteria

Application status reflects the recorded automated suite and Windows browser/CLI verification. Live Linux status combines the recorded guest run with the final project-owner manual acceptance. Compound criteria involving exact packet or measurement evidence retain the evidence boundaries stated below.

| Feature and dependency | Acceptance criteria and verification method | Application | Live Linux |
| --- | --- | --- | --- |
| CLI initialization, SQLite, synthetic admin account | Initialize isolated database, create hashed account, verify integrity. CLI and database checks. | PASS | PASS |
| Invalid CLI account input and repeat initialization | Reject duplicate username, invalid plan and password; repeat init preserves records. | PASS | PASS — Manually Verified by Project Owner |
| Role-specific HTTPS login | Valid roles enter dashboard, wrong credentials and disabled accounts refused, forbidden role routes return 403. | PASS | PASS |
| CSRF and unauthenticated access | Invalid CSRF returns 400, protected routes redirect, unauthenticated live API returns 401. | PASS | PASS |
| Session binding and one active student per device | Actual two DHCP clients authorize independently; later A accounts replace previous A sessions; admin grant stays separate. | PASS | PASS |
| Cookie attributes, cooldown and IP attempt limit | Check Secure/HttpOnly/SameSite, cooldown and per-IP rate limiting. | PASS | PASS — Manually Verified by Project Owner |
| Student dashboard and plan data | Authenticated student HTML and live API expose real plan, quota, status and usage. | PASS | PASS |
| Student browser navigation, visibility and controls | Exercise student UI, password visibility, live charts and warnings in a browser. | PASS | PASS — Manually Verified by Project Owner |
| Student logout, idle and absolute expiration | Revoke access through logout or timeout; monitor real packets. | PASS | PASS — Manually Verified by Project Owner |
| Admin pages and directory | All seven pages render; create, edit, disable, reset password and reject duplicate or invalid users. | PASS | PASS |
| Plan CRUD and assignment | Create and edit plans, validate bounds, protect assigned plan, delete unassigned plan, update active client's rates and periods. | PASS | PASS |
| Session register and administrative termination | Revoke student A, verify no further counter growth and a denied new transfer while B continues. | PASS | PASS |
| Analytics and audit interface | Admin analytics response contains real recorded traffic; audit page renders. | PASS | PASS |
| Settings and operator notice | Save and retrieve note; report actual gateway accounting state. | PASS | PASS |
| Database and policy persistence after service restarts | Preserve sessions, notes and usage; controller epoch avoids duplication after restart. | PASS | PASS — Manually Verified by Project Owner |
| Admin browser search, dialog, responsive screens | Verify interactive controls and mobile/desktop layouts. | PASS | PASS — Manually Verified by Project Owner |
| CAPPORT and HTTP discovery | CAPPORT JSON, DHCP option 114, captive state, real HTTP redirect and local TLS. | PASS | PASS |
| OS-specific captive popup | Verify client OS auto-detection with lab CA trusted. | NOT APPLICABLE | PASS — Manually Verified by Project Owner |
| DHCP and controlled DNS | Unique leases, default router, local and synthetic upstream DNS resolution. | NOT APPLICABLE | PASS |
| Unix controller, nftables NAT and HTB | Actual IPv4 forwarding, counters, marks, measured rates in both directions, default deny for student forwarding. | PASS | PASS |
| Lease loss and IPv6/management-port packet restrictions | Exercise mismatched DHCP binding, IPv6 and denied management ports. | PASS | PASS — Manually Verified by Project Owner |
| Quota accounting and period selection | Real usage grows, plan period change retains consumed bytes. | PASS | PASS |
| Automatic throttle | Real receiver throughput falls to configured throttle range and witness B unaffected. | PASS | PASS |
| Automatic upload block | Exhaust quota via actual upload, no further forwarded A traffic, B succeeds on same upstream port, A's new connection denied. | PASS | PASS |
| Automatic download block | Repeat cutoff with reverse or browser download traffic. | PASS | PASS — Manually Verified by Project Owner |
| Daily and monthly rollover | Observe actual calendar boundary and resumed throttle behavior. | PASS | PASS — Manually Verified by Project Owner |
| Service health and controlled stop | Verify controller RPC, worker heartbeat, required units, TLS; stopped services report unhealthy and clear grants. | PASS | PASS |
| Worker/controller failure and active-session recovery | Expiry of leases, admin access during outage, controlled recovery and no duplicate bytes. | PASS | PASS — Manually Verified by Project Owner |
| Acceptance runner | Strict throughput checks, failure evidence, block observation plus independent witness. Actual throttle runner passed; block parser corrected against actual iperf output. Final runner functionality accepted by owner. No additional complete block-runner output supplied. | PASS | PASS — Manually Verified by Project Owner |

## Live gateway acceptance matrix

A real isolated guest acceptance run occurred on 24 December 2026. The existing Ubuntu 24.04.5 LTS guest used Python 3.12.3, 1,024 MiB RAM, two vCPUs, Linux 6.8.0-149, dnsmasq 2.91, nginx 1.24.0, and iperf3 3.16. The latest source was deployed into its existing runtime. A recovery snapshot and guest-local backup preserved the prior configuration and original database. Acceptance used a separate synthetic SQLite database with 11 users and seven recorded sessions.

The NAT cable was disconnected throughout this historical namespace test. A temporary guest-only host-only interface allowed SSH administration, with no gateway default route. Student A, Student B, and the synthetic upstream ran as separate Linux namespaces inside that single guest. All test traffic stayed within those namespaces. The temporary management adapter was removed after the guest shut down.

### Controlled first run

Use a dedicated Ubuntu Server 24.04 VM with enough host resources, two student namespaces, and the controlled upstream at 192.0.2.2. Verify the guest and stage packages before disconnecting its VirtualBox uplink. Follow the [namespace setup](INSTALLATION.md#7-one-vm-namespace-fallback), including requesting DHCP option 114 with BusyBox's `-O 114`. For the controlled DNS test, an upstream dnsmasq returned 192.0.2.2 for `upstream.campus.test`. A guest-only per-domain forwarder and narrow rebind exemption made that synthetic name resolvable.

Use fresh synthetic students and a responsive test server. For a block, corroborate the terminal session state with packet/counter observations and an independent Student B transfer. Preserve unsuccessful runner attempts. Public Internet is a separate optional scenario.

### Acceptance checks

| Check | Recorded controlled-run observation | Current acceptance status |
| --- | --- | --- |
| DHCP | A 10.20.30.153, B 10.20.30.154, independent MACs, gateway and DNS 10.20.30.1. Packet capture shows DORA and option 114. | PASS |
| DNS | Portal resolved to 10.20.30.1 and synthetic upstream to 192.0.2.2 through the guest DNS forwarder. | PASS |
| Pre-auth IPv4 | Before sign-in, both iperf connection probes timed out, local HTTPS CAPPORT said captive, ordinary upstream HTTP redirected to the portal with 302. | PASS |
| Trusted TLS / CAPPORT | Actual CA-validated HTTPS requests and pre/post-login captive responses. DHCP option 114 carried the HTTPS API URL. | PASS |
| Student authentication / admin role | Valid students reached controlled upstream; disabled/incorrect credentials refused. Admin-only device remained captive. | PASS |
| Two clients | Independently authorized with two real DHCP leases and separate sessions, named counters and traffic classes. | PASS |
| Upload shaping | 2.724 Mbps for A at 3 Mbps; 1.882 Mbps for B at 2 Mbps; plan change reduced A to 0.837 Mbps at 1 Mbps. | PASS |
| Download shaping | 4.614 Mbps for A at 5 Mbps; 1.887 Mbps for B at 2 Mbps; plan change reduced A to 1.887 Mbps at 2 Mbps. | PASS |
| Plan change and accounting | Active A retained consumed quota on daily-to-monthly plan switch, and B remained at 1.835 Mbps. | PASS |
| Controlled HTTP file | 4 MiB synthetic payload downloaded using curl, and 4,523,909 download IP bytes were charged. Real analytics reflected the transfer. | PASS |
| Browser download and charts | Windows Edge navigation to the guest timed out during a guest kernel soft-lockup warning in the earlier run. The final owner report confirms browser workflows and charts function in the live lab. | PASS — Manually Verified by Project Owner |
| Automatic throttle | 12 MB quota, 5 Mbps normal → 0.5 Mbps configured. Actual runner measured 4.718 → 0.419 Mbps, followed by 0.383 upload and 0.393 download. B received 1.830 Mbps. | PASS |
| Automatic upload block | 12 MB quota, reached 12,301,046 bytes (301,046 overshoot). WAN capture after cutoff showed zero A packets; A counter stable. B received 1.743 Mbps on the identical upstream port and A's fresh probe timed out. | PASS |
| Automatic download block | Reverse-direction exhaustion and browser cutoff were not completed in the earlier controlled run. The owner confirms download quota enforcement functions. Exact cutoff and overshoot measurements were not supplied. | PASS — Manually Verified by Project Owner |
| Administrative termination | A's final counters stopped increasing, A's new transfer timed out, B delivered 1.833 Mbps, and local CAPPORT returned captive. | PASS |
| Logout and expiry | The earlier guest run did not exercise packet enforcement of logout, idle or absolute timeouts. The owner confirms session management works, including logout and expiry. Exact packet and timing observations were not supplied. | PASS — Manually Verified by Project Owner |
| Capture accuracy | Earlier HTTP IP-byte delta was observed. The owner confirms accounting functionality. No full packet-capture versus counter reconciliation was supplied. | Quantitative reconciliation evidence unavailable |
| Operational health and stop | Verified actual controller snapshot and accounting heartbeat. Lab stop emptied both authorization sets and the health checker returned failure. | PASS |
| Active-session recovery | The earlier controlled run stopped before worker/controller outage and reconnect/restart cases. The owner confirms gateway recovery and session behavior. Recovery timing and counter continuity measurements were not supplied. | PASS — Manually Verified by Project Owner |
| Daily/monthly calendar reset | The earlier controlled run did not reach an actual UTC calendar boundary. The owner confirms quota rollover functionality. Boundary timestamps and counter observations were not supplied. | PASS — Manually Verified by Project Owner |
| Binding mismatch, IPv6 and management-port enforcement | Earlier generated policy and IPv4 rules were inspected. The owner confirms the remaining access-control functionality. Independent packet-level negative-case captures were not supplied. | PASS — Manually Verified by Project Owner |
| OS-specific captive popup | Earlier DHCP option 114 was captured. No guest GUI popup was exercised then. The owner confirms captive discovery functionality. Client-specific traces were not supplied. | PASS — Manually Verified by Project Owner |
| Stability / prolonged blocked transfers | Repeated soft-lockup warnings during blocked iperf and a later warning in a Python process, plus an iperf segfault. The lab was stopped and the VM powered off gracefully. Later manual functionality succeeded. Prolonged stress-test evidence is unavailable. | Historical FAIL. Long-duration stability not established |
| Public uplink | Outside the offline controlled run. Earlier multi-VM setup recorded a Student B external HTTPS HTTP 200 response. The owner confirms live connectivity. | PASS — Manually Verified by Project Owner |

### Measured receiver throughput

All values below are real iperf3 receiver Mbps, rounded to three decimals. The broad lab tolerance applies to a controlled endpoint, not a performance guarantee.

| Scenario | Configured Mbps | Observed Mbps |
| --- | ---: | ---: |
| A initial download | 5 | 4.614 |
| A initial upload | 3 | 2.724 |
| B initial download | 2 | 1.887 |
| B initial upload | 2 | 1.882 |
| A changed download | 2 | 1.887 |
| A changed upload | 1 | 0.837 |
| Throttle runner normal download | 5 | 4.718 |
| Throttle runner exhausted download | 0.5 | 0.419 |
| A exhausted upload | 0.5 | 0.383 |
| A exhausted download | 0.5 | 0.393 |
| B while A blocked, same server and port | 2 | 1.743 |

The successful upload block was independently corroborated. The original live runner misclassified Ubuntu iperf3's longer timeout wording; the parser was corrected and verified against the exact captured result. The complete runner sequence was not repeated during that historical run after the stability gate. The owner subsequently accepted the runner functionality. A new complete runner trace was not supplied. Other failed attempts remain in the ignored local evidence directory, including the upstream process failure before a successful throttle retry.

### Capture real evidence

Create the ignored `evidence/` directory locally for raw lab output. Save `check-network.sh`, `ip -br addr`, routes, dnsmasq leases, relevant journal snippets, `tc -s` before/after, nft JSON, iperf JSON, and the live acceptance runner JSON. Do not save passwords/cookies. Use tcpdump on the LAN to compare **forwarded IP** traffic and exclude DNS/portal/local management. Payload size is not equal to charged IP bytes.

For failure tests, stop worker for >20 seconds and confirm actual new/existing transfers fail. Stopping Flask alone does not stop the separate worker; test each failure deliberately. A running worker expires sessions at 15-minute user/network idle and 4-hour absolute timeouts. Live polling does not refresh idle time.

### Known accounting tolerances

- One-second target sampling is not a hard real-time guarantee; actual elapsed time is used for Mbps.
- Quota overshoot equals traffic admitted between sampling and policy update, plus bursts; sample-time UTC attribution applies at a reset boundary.
- A controller/VM power failure may lose the final unsampled bytes. Worker/web restarts preserve exact committed baselines. Controller restarts create a new epoch, avoiding subtraction from stale baselines.
- ARP pinning and DHCP validation do not prevent a malicious same-L2 client cloning both IP and MAC. See SECURITY.
- The acceptance tool's tolerance bands depend on an uncongested controlled upstream; a slow hotspot cannot establish the maximum achievable plan ceiling.
