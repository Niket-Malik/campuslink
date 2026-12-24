# Project audit summary

## Scope

The recorded review covers the Windows demonstration and the Linux gateway lab. The latest documentation update incorporates the operator's manual multi-VM results. No new automated or live networking tests were run during that update.

## Verified results

- Windows regression: 52 tests passed on Python 3.12 and 3.14. The Windows HTTPS preview, account workflows, browser layouts and persistence were checked.
- Controlled Linux namespace run: DHCP and CAPPORT, DNS, IPv4 forwarding, two independent clients, upload/download shaping, plan changes, accounting, automatic throttling, upload quota blocking, administrative termination and safe stop passed.
- The operator reports that the multi-VM DHCP, forwarding, shaping, quota enforcement, session termination, Student A/B and browser access checks passed. Additional measurements and raw evidence were not supplied with that report.
- The earlier gateway setup session recorded an HTTP 200 response from an external HTTPS request on Student B and an HTTP 200 response from the Windows admin login endpoint.

See [TESTING.md](../TESTING.md) for measured rates, test boundaries and outstanding cases.

## Confirmed fixes

| Finding | Resolution |
| --- | --- |
| nftables controller startup failed on a reserved chain name | Renamed the chains to captive_redirect and source_nat. Subsequent live rules and forwarding passed. |
| Health check could report a false success | Added a controller socket snapshot and recent accounting heartbeat check. The controller unit uses readiness notification. |
| Block runner misread an iperf timeout | Updated the parser and regression fixture using the observed timeout. The complete runner sequence was not repeated after the stability gate. |
| Gateway had no public uplink in the offline topology | The multi-VM deployment uses a gateway-only VirtualBox NAT adapter with DHCP. Student B's external HTTPS request succeeded. The synthetic namespace topology remains offline by design. |

## Limitations and open verification

The earlier controlled run recorded kernel soft lockups and an iperf crash. That run was stopped safely. The operator's later manual pass does not establish long-duration stability or explain the earlier faults.

Detailed download-direction quota cutoff measurements, actual UTC calendar rollover, full worker/controller outage recovery, packet-level binding mismatch and IPv6/management-port negative cases, and exact packet-capture accounting reconciliation remain unverified at the documented level. Browser and session workflows were reported passed, while precise timer-boundary and OS captive-popup behavior remain unverified.

Quota enforcement samples counters and can overshoot between updates. A sudden crash can lose unsampled bytes. IP/MAC binding is suitable for the isolated lab and is not strong identity. See [SECURITY.md](../SECURITY.md).

## Publication review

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
