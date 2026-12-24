# CampusLink user guide

For installation, startup and shutdown, see [Installation and operations](../INSTALLATION.md#6-running-campuslink-after-initial-setup).

Choose [Windows demonstration mode](WINDOWS_SETUP.md) for local administrator workflows or the [Linux gateway lab](../INSTALLATION.md) for student network authorization. Each mode uses HTTPS and accounts created by the operator.

For first-time VirtualBox student setup and automatic Windows access to the live admin portal, see [VirtualBox installation](../INSTALLATION.md#1-first-time-virtualbox-configuration). Once configured, start the gateway VM and open `https://192.168.56.10/admin/login` in Windows.

The existing gateway uses a VirtualBox NAT uplink for Internet access. Keep student adapters on `campus-lab` only. The Windows host must be online for external sites to work.

## Student workflow in the Linux gateway lab

1. Connect to the isolated lab LAN and obtain a DHCP lease. Open `https://portal.campus.test/student/login` in a client that trusts the lab CA.
2. Sign in with the username and password assigned by the administrator. A valid account also requires an active plan and a matching gateway binding. A wrong password, disabled account, expired quota under a block plan, or unavailable gateway can prevent sign-in.
3. **Your connection** shows the current plan, download and upload limits, remaining quota and reset period, session details, and the ten most recent connections.
4. **Live Internet activity** shows sampled rates and usage. Configured plan limits are shown separately. First or stale samples may read **Unavailable**. Quota warnings explain when the gateway blocks or throttles the session. A blocked session needs a fresh sign-in after the reset. Throttled sessions can regain their ordinary speed at the next applicable reset.
5. Scroll the left sidebar to the bottom, below your student name, and click **Sign out** to close the session. On narrow screens first open the navigation menu. Automatic dashboard polling does not refresh the idle timer. The default limits are 15 minutes idle and four hours absolute.

![Student dashboard with authorized connectivity, measured traffic charts and quota consumption](screenshots/student-dashboard.png)

*Student traffic overview. The live charts show sampled throughput and consumed quota.*

![Student B plan details, usage breakdown, session duration and recent connection history](screenshots/student-dashboard-live.png)

*Student plan and connection details. The assigned ceilings, remaining allowance and session duration are shown together. The VM MAC address has been redacted.*

## Administrator workflow

Sign in at `https://portal.campus.test/admin/login` from the Linux lab or `https://192.168.56.10/admin/login` from Windows after configuring management access. The Windows demonstration uses `https://localhost:8443/admin/login` with its own database. Use a separate browser profile to keep admin and student cookies independent.

| Screen | How to use it |
| --- | --- |
| **Overview** | Check student and session totals, tracked traffic, quota events, and accounting availability. Session and traffic metrics depend on the Linux gateway. |
| **Students** | Use **Add student** to create a user, set an initial password, and choose an active plan. Use search to filter by name, username or plan. **Edit / details** changes the display name, plan and enabled status, resets the password, and shows recent session records. Resetting the password revokes the student's active session. |
| **Internet plans** | Create a plan with separate upload and download limits in Kbps, a quota in decimal MB, a UTC daily or monthly reset, and a block or throttle policy. Set throttle limits at or below normal limits. Edit, deactivate, or delete an unassigned plan. |
| **Live sessions** | Review the active student client list, measured rates, quota usage and recent sessions. Terminate an active student session from the session table. The portal remains reachable after gateway access is revoked. |
| **Analytics** | View recorded usage by day and student, plan assignment counts, and session and quota events. Refresh for newer historical totals. Empty charts indicate that the relevant activity has yet to be recorded. |
| **Audit trail** | Search recent actions by actor, action or details. Use recorded session and policy events when diagnosing a lab run. |
| **Settings** | Review timeouts, the lease duration and last accounting sample. Save a note for operators. Gateway interfaces and subnet are configured separately inside Ubuntu. |

![Administrator directory of demonstration students showing assigned Internet plans, recorded traffic and enabled status](screenshots/student-management.png)

*Student directory. Administrators can add accounts, search by name or plan, and use Edit / details to manage individual students.*

When the gateway is unavailable, the admin can still sign in and record changes. A connectivity change may take effect when enforcement recovers or when an existing gateway lease expires. Use [Troubleshooting](../TROUBLESHOOTING.md) if accounting fails to resume.

To demonstrate a plan or quota against real traffic, use [DEMO_GUIDE.md](../DEMO_GUIDE.md) and save evidence using [TESTING.md](../TESTING.md).
