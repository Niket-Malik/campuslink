# CampusLink

CampusLink is a captive portal and Linux gateway lab for demonstrating how a campus network can authenticate students, assign Internet plans, enforce quotas and account for traffic.

[Quick start](#quick-start) · [Features](#features) · [Architecture](#architecture) · [Screenshots](#screenshots) · [Verification](#verification) · [Guides](#guides)

## Problem and objectives

A shared network needs a way to control access and allocate bandwidth fairly. CampusLink connects a browser-based administration interface to Linux packet filtering and traffic control. Students sign in, view their usage and receive access under their assigned plan.

## Quick start

### Windows demonstration

The Windows mode runs a local HTTPS portal for administrator workflows. It does not authorize student Internet traffic.

1. Follow the one-time [Windows setup](docs/WINDOWS_SETUP.md) to install Python, initialize the database and trust a local certificate.
2. In PowerShell, from the project root, run:

```powershell
$env:PORTAL_OFFLINE = '1'
$env:PORTAL_DATABASE = Join-Path (Get-Location) 'instance/preview.sqlite'
$env:PORTAL_SECRET = (Get-Content 'instance/preview-secret.txt' -Raw).Trim()
$env:TRUST_LOCAL_PROXY = '0'
.\.venv\Scripts\python.exe -m flask --app campus:create_app run --host localhost --port 8443 --cert instance/localhost.crt --key instance/localhost.key --no-debugger --no-reload
```

Open [Administrator sign-in](https://localhost:8443/admin/login). Press **Ctrl+C** to stop.

### Linux gateway demonstration

For a configured VirtualBox lab, start **campus-gateway**, wait for Ubuntu to boot, then open [Windows administrator sign-in](https://192.168.56.10/admin/login). Confirm both student adapters are Internal Network **campus-lab**, start **student-a** and **student-b**, and open **https://portal.campus.test/student/login** inside each student VM. The Windows host must be online for public Internet access.

For a new deployment, follow the [multi-VM installation and daily operations guide](INSTALLATION.md). It covers VirtualBox adapters, Ubuntu, certificates, accounts, source updates and troubleshooting. The separate [namespace acceptance environment](INSTALLATION.md#7-one-vm-namespace-fallback) uses a synthetic upstream for controlled packet testing.

## Deployment modes and requirements

| Mode | Environment | Purpose |
| --- | --- | --- |
| Windows preview | Windows, Python 3.12–3.14 | Explore administrator workflows |
| Multi-VM gateway | VirtualBox, Ubuntu Server 24.04, two Linux desktop guests | Real captive portal, client traffic and policy enforcement |
| Namespace acceptance | Dedicated Ubuntu gateway VM | Controlled DHCP, iperf3 and quota checks against a synthetic upstream |

See [hardware and software prerequisites](INSTALLATION.md#before-you-begin) for sizing and downloads. The operator creates application passwords during initialization.

## Features

- Role-specific HTTPS sign-in, student and plan management, session termination and audit history.
- Student dashboards with measured upload/download rates, usage, quota and session history.
- DHCP and DNS with captive discovery, IPv4 forwarding and NAT, per-student traffic shaping.
- Daily or monthly UTC quotas with block or throttle policies and sampled accounting.
- Restricted controller socket, expiring network grants and an independent accounting worker.

## Architecture

The multi-VM deployment uses a dedicated gateway and two student VMs on the campus-lab Internal Network. A host-only link provides Windows management access, and a gateway NAT adapter supplies the uplink.

```mermaid
flowchart LR
    W["Windows admin"] -->|Host-only HTTPS| G["Ubuntu gateway"]
    A["Student A"] --- L["campus-lab"]
    B["Student B"] --- L
    L <-->|DHCP, DNS, HTTPS, IPv4| G
    G <--> N["VirtualBox NAT"]
    N <--> I["Internet"]
```

Inside the gateway, nginx terminates TLS, Flask/Waitress handles the portal, and a restricted Unix socket connects policy operations to the Linux controller.

```mermaid
flowchart TD
    B["Browser"] -->|HTTPS| N["nginx"]
    N --> P["Flask / Waitress"]
    P --> D[("SQLite WAL")]
    W["Accounting worker"] --> D
    P --> S["Restricted Unix socket"]
    W --> S
    S --> C["Linux controller"]
    C --> F["nftables: filtering, NAT, counters"]
    C --> T["tc: HTB on LAN and WAN egress"]
```

The controller programs nftables and HTB separately. Packet marks select WAN egress classes for uploads and LAN egress classes for downloads.

**Stack** — Python, Flask, Jinja, Waitress, SQLite, bcrypt, JavaScript, Chart.js, Ubuntu, systemd, nginx, dnsmasq, nftables and iproute2.

## Computer Networks concepts

| Concept | Implementation |
| --- | --- |
| DHCP and DNS | dnsmasq leases, gateway/DNS options and CAPPORT option 114 |
| Routing and NAT | IPv4 forwarding and source NAT across LAN and WAN |
| Access control | DHCP/neighbor-validated IP and MAC bindings, expiring nftables grants |
| Traffic control | HTB classes for upload and download |
| Accounting | Named kernel counters, sampled byte deltas and quota reconciliation |
| TLS | Local lab CA and HTTPS portal; no interception of external HTTPS |

## Screenshots

Seven application screenshots illustrate the live gateway and Windows demonstration.

### Live Linux gateway

![Live administrator dashboard showing online accounting, student traffic and quota status](docs/screenshots/admin-dashboard.png)

Administrator overview captured directly from the running gateway in a Windows browser. The displayed rates and quota totals are real application samples.


![Administrator student directory with searchable student accounts, assigned plans, recorded usage and access status](docs/screenshots/student-management.png)

The administrator can review synthetic student accounts, inspect assigned plans and usage, and manage access from the directory.

![Student dashboard with real quota usage and sampled throughput history](docs/screenshots/student-dashboard.png)

Student B's live dashboard shows authorized access, cumulative usage, remaining quota and sampled rates. Captured from the running VirtualBox guest at native pixel scale and cropped to the application viewport.

![Student B plan details showing configured download and upload limits, remaining allowance, usage breakdown and session history](docs/screenshots/student-dashboard-live.png)

Student B's plan and connection details show the assigned bandwidth ceilings, monthly quota, usage in each direction and session duration. The VM MAC address has been redacted.

[Internet plans and quota policies](docs/screenshots/plan-management.png) · [Usage analytics and session activity](docs/screenshots/usage-monitoring.png)

The plans view shows configured limits and quota actions. Analytics charts show recorded traffic and events in the demonstration database; the chart grid is cropped from a full-page browser capture.

### Windows demonstration

![Windows demonstration administrator sign-in screen with a notice that Linux gateway networking is unavailable](docs/screenshots/windows-admin-login.png)

The Windows preview provides local administrator workflows using a separate SQLite database. Live gateway accounting is unavailable in this mode.

## Verification

The recorded Windows suite passed **52 tests** on Python 3.12 and 3.14. Earlier controlled Linux namespace tests measured real DHCP, forwarding, two-client shaping, throttle, upload quota blocking and administrative termination. **Final live functional acceptance: PASS — Manually Verified by Project Owner.** The project owner confirms all previously outstanding application and networking scenarios passed, including Linux browser workflows, download quota enforcement, daily/monthly rollover, gateway recovery and session management. No new quantitative measurements accompany the owner report. A separate Student B HTTPS request and Windows admin login endpoint returned HTTP 200 in the prior setup session.

See [TESTING.md](TESTING.md) for the acceptance matrix, recorded measurements and evidence boundaries, and [the audit summary](docs/PROJECT_AUDIT.md) for findings.

Windows demonstration and Linux gateway modes are ready for their documented lab workflows. The project is functionally complete within its intended scope and suitable for portfolio demonstration.

## Guides

- [Installation and operations](INSTALLATION.md)
- [Windows demonstration setup](docs/WINDOWS_SETUP.md)
- [User guide](docs/USER_GUIDE.md)
- [Demonstration walkthrough](DEMO_GUIDE.md)
- [Architecture and packet flow](ARCHITECTURE.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [Security boundaries](SECURITY.md) and [physical deployment considerations](DEPLOYMENT.md)

## Limitations

This is a single-gateway IPv4 lab. Quotas are sampled and can overshoot between updates; abrupt failure can lose unsampled bytes. MAC/IP bindings can be cloned on a shared LAN. Peer isolation requires switching controls. Earlier low-memory namespace testing observed kernel soft lockups. The successful final manual acceptance establishes functional readiness in the isolated lab. Long-duration stability, exact counter reconciliation, recovery timings and additional packet-level measurement evidence remain outside the documented measurement scope. See the test matrix for details.


## Project structure

| Path | Responsibility |
| --- | --- |
| campus/ | Flask routes, templates, SQLite schema, authentication and accounting |
| gateway/ | Privileged Linux controller and policy reconciliation |
| deploy/ | systemd services and gateway configuration example |
| scripts/ | Installation, startup, shutdown, TLS and acceptance helpers |
| tests/ | Application and networking policy regressions |
| docs/ | Usage guides, audit summary and screenshots |

## Workflows

Administrators create students and plans, assign limits, monitor usage and terminate sessions. Students authenticate on the isolated LAN, use their allotted bandwidth and quota, and sign out to revoke access. Read the [user guide](docs/USER_GUIDE.md) for detailed steps.

## Future improvements

- Validate longer-duration dual-client operation and recovery under load.
- Add stronger network identity and switching controls before any production deployment.
- Evaluate precise accounting, counter reconciliation and IPv6 support.

## License

CampusLink is available under the [MIT License](LICENSE). Vendored Chart.js retains its [own license](campus/static/Chart-LICENSE.md).
