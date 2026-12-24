# Project audit summary

## Scope

The recorded review covers the Windows demonstration and the Linux gateway lab. The latest documentation update incorporates the project owner's final manual live acceptance of all previously outstanding functions. No new automated or live networking tests were run during that update.

## Verified results

- Windows regression: 52 tests passed on Python 3.12 and 3.14. The Windows HTTPS preview, account workflows, browser layouts and persistence were checked.
- Controlled Linux namespace run: DHCP and CAPPORT, DNS, IPv4 forwarding, two independent clients, upload/download shaping, plan changes, accounting, automatic throttling, upload quota blocking, administrative termination and safe stop passed.
- **PASS — Manually Verified by Project Owner** for all previously outstanding application and networking functions, including Linux browser workflows, download quota blocking, daily/monthly rollover, session management and gateway recovery. The owner also confirms the remaining access-control and captive discovery functions. Additional measurements and raw evidence were not supplied.
- The earlier gateway setup session recorded an HTTP 200 response from an external HTTPS request on Student B and an HTTP 200 response from the Windows admin login endpoint.

See [TESTING.md](../TESTING.md) for the current acceptance matrix, measured rates and evidence boundaries.

## Confirmed fixes

| Finding | Resolution |
| --- | --- |
| nftables controller startup failed on a reserved chain name | Renamed the chains to captive_redirect and source_nat. Subsequent live rules and forwarding passed. |
| Health check could report a false success | Added a controller socket snapshot and recent accounting heartbeat check. The controller unit uses readiness notification. |
| Block runner misread an iperf timeout | Updated the parser and regression fixture using the observed timeout. The historical runner sequence was halted at the stability gate. The owner later accepted its functionality. No new runner trace was supplied. |
| Gateway had no public uplink in the offline topology | The multi-VM deployment uses a gateway-only VirtualBox NAT adapter with DHCP. Student B's external HTTPS request succeeded. The synthetic namespace topology remains offline by design. |

## Limitations and measurement evidence

The earlier controlled run recorded kernel soft lockups and an iperf crash. That run was stopped safely. The project owner's later manual pass establishes functional readiness for the isolated lab. Long-duration stability and the causes of the earlier faults remain undetermined.

The project owner confirms these previously outstanding functional scenarios passed. Independent evidence for detailed reverse quota cutoff, UTC boundary timing, worker/controller recovery timing, packet-level negative cases, exact capture-to-counter reconciliation and client-specific captive-popup traces is unavailable. The functional result and quantitative evidence are recorded separately.

Quota enforcement samples counters and can overshoot between updates. A sudden crash can lose unsampled bytes. IP/MAC binding is suitable for the isolated lab and is not strong identity. See [SECURITY.md](../SECURITY.md).

## Publication review

Windows demonstration and Linux gateway workflows are ready for their documented use. Owner-reported functional acceptance is complete within the isolated lab scope, and the published project is suitable for portfolio demonstration.

The documentation, safe configuration examples and demonstration screenshots are prepared for publication. Raw evidence, fixture previews, databases, keys, local environment files and temporary files are excluded. All eight Mermaid diagrams parsed and rendered locally with Mermaid 11.17.2 in Edge. Deployment guides specify the isolated network and gateway-only NAT uplink required for student access. The gallery includes the genuine live application captures and the Windows demonstration sign-in screen.

### Current public screenshot gallery

The screenshot collection now contains seven PNGs. The owner-supplied captures show the live student directory and Student B plan details. The latter complements the existing live traffic chart. The VM MAC address was covered with an opaque mask, and the original was preserved in ignored local evidence. Both new captures retain their original pixel dimensions.

| Screenshot | Resolution | View |
| --- | --- | --- |
| [admin-dashboard.png](screenshots/admin-dashboard.png) | 1910 × 974 | Live administrator overview |
| [student-management.png](screenshots/student-management.png) | 1920 × 979 | Student account directory |
| [plan-management.png](screenshots/plan-management.png) | 1910 × 974 | Internet plans |
| [student-dashboard.png](screenshots/student-dashboard.png) | 1853 × 910 | Live traffic charts |
| [student-dashboard-live.png](screenshots/student-dashboard-live.png) | 1848 × 1002 | Assigned plan and quota details |
| [usage-monitoring.png](screenshots/usage-monitoring.png) | 1580 × 945 | Historical traffic and session statistics |
| [windows-admin-login.png](screenshots/windows-admin-login.png) | 1440 × 1000 | Windows demonstration sign-in |

These screenshots document interface state and add no new independent networking measurements.
