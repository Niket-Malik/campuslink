# Troubleshooting

| Symptom | Inspect / resolve |
|---|---|
| Windows begins paging or a VM will not start | Check Task Manager. Shut down the lab gracefully, release memory, and use the one-VM namespace fallback. Start with the recommended 2 GiB gateway if enough RAM is available for both Windows and the VM. A low-memory boot is not yet a measured minimum for full acceptance. |
| VirtualBox reports virtualization unavailable | Open Windows Task Manager → Performance → CPU and check virtualization status; inspect the VM's VirtualBox log. Follow the VirtualBox support guidance before changing firmware or host virtualization features. |
| Guest kernel reports `watchdog: BUG: soft lockup` or iperf3 exits unexpectedly | Stop traffic and check `free -m`, Windows Task Manager, `sudo journalctl -k`, and the guest's iperf listener with `sudo ip netns exec campus-upstream ss -lntp`. Retain the logs. A repeated warning warrants stopping the lab and shutting down the guest normally. The 1 GiB acceptance run observed this limitation even with free guest RAM and no swap use, so RAM pressure alone does not establish the cause. |
| Python or pip is unavailable | In Windows PowerShell run `py -3.14 --version`. Install a supported 3.12–3.14 interpreter if needed, then use `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` inside the project root. |
| PowerShell blocks virtual environment activation | Run `.\.venv\Scripts\python.exe` directly. Activation is optional. |
| Port 8443 already in use | In PowerShell run `Get-NetTCPConnection -LocalPort 8443 -State Listen`. Stop the previous preview with Ctrl+C or select a different local port and update the browser URL. |
| Preview database or secret missing | From the project root follow the one-time [Windows initialization](docs/WINDOWS_SETUP.md#2-initialize-the-database-and-create-local-demo-accounts). If the database already exists, keep its secret and avoid recreating existing accounts. |
| Linux service startup fails | From the isolated guest check `sudo systemctl status campus-network campus-controller campus-accounting campus-web campus-dns nginx` and the journal's first failure. Verify the installed dependencies, LAN/WAN device names, and `/etc/campus` configuration. |
| No student DHCP | Confirm the exact Internal Network name on both VMs, cable connected, LAN interface in gateway.json and `systemctl status campus-dns`; inspect `/var/lib/misc/dnsmasq.leases`. Never add NAT to a student as a workaround. |
| dnsmasq cannot bind | Check `ss -lntup`, selected LAN address, duplicate dnsmasq processes. This configuration binds the LAN only and can coexist with resolved on loopback; do not disable unrelated host services blindly. |
| Portal hostname fails | DHCP DNS must be 10.20.30.1; inspect `getent hosts portal.campus.test`. Namespace `/etc/netns/<name>/resolv.conf` must match custom gateway IP. |
| Certificate warning | Import verified campus-ca.crt into system/browser trust, use the exact portal hostname, verify clocks and certificate expiry. Do not enter credentials through warnings. |
| Cannot POST on Windows | Offline preview still requires HTTPS; Flask's read-only HTTP login page is not permission to submit credentials without TLS. Use a trusted dev certificate or the Ubuntu nginx setup. |
| Login says no binding | Client must be on the LAN with a valid DHCP lease and matching neighbor MAC. Inspect `ip neigh show dev LAN` and leases. Use client ping/portal request to populate neighbor discovery. Root static bindings are only for intentionally configured clients. |
| Correct password refused | Check role-specific login page, disabled account, cooldown, exhausted block quota, inactive plan and controller journal. No active plan means no network authorization. |
| Dashboard shows unavailable | Check campus-accounting and campus-controller. First rate sample needs two snapshots. Stale >4 seconds or ended sessions show unavailable, not 0. Plan ceilings are not speed measurements. |
| Browser is idle despite website open | Cached pages/local content may transfer nothing. Use a genuine download. Check that client's only external route is the gateway. Live API polling intentionally does not extend idle time. |
| Badge changed but Internet still works | Test a new external connection and an ongoing transfer; inspect leased sets. Check for another VM adapter, IPv6 tunnel/bypass, extra firewall managers, and whether traffic crosses the configured interfaces. Mark acceptance failed until actual packet blocking is proved. |
| Throughput not limited | Test an endpoint beyond WAN, not the gateway LAN address. Inspect `tc -s class/filter` on both interfaces and nft marks/counters. Shared WAN/host bottlenecks can make throughput lower than the ceiling. |
| Upload works but download fails | Review WAN/LAN directions, conntrack related/established return policy, NAT and destination leased set. Check upstream server firewall and endpoint route. |
| Usage differs from file size | Counters charge forwarded IP bytes in both directions including headers, ACKs and retransmissions; application payload is smaller. Exclude local portal/DNS from packet-capture comparisons. |
| Quota is exceeded slightly | One-second polling plus processing delay/bursts allows overshoot. Measure it; it is expected. A failed worker may leave a lease valid for up to 20 seconds. |
| New login ends another browser | One active session per user. Use separate student accounts and separate browser profiles for admin versus student. |
| Plan cannot be deleted | It is still assigned to a user. Reassign users first. Inactive plans revoke connected users on reconciliation. |
| Namespace fallback fails after reboot | Recreate bridge/namespaces before services, then request DHCP again. These helper resources are not persisted automatically. |
| Worker DB locked | Another write transaction or slow controller may hold the SQLite lock. Check journals, disk permissions, and sampling latency; do not run multiple workers unnecessarily. |

Useful gateway commands:

**Ubuntu gateway VM — Terminal**

```bash
sudo journalctl -u campus-controller -u campus-accounting -u campus-web -n 100 --no-pager
sudo systemctl status campus-dns campus-controller campus-web campus-accounting
sudo bash /opt/campus/scripts/check-network.sh
ip -br addr
ip route
sudo ss -lntup
sudo nft -j list table inet campus
sudo tc -s class show dev campus-wan
sudo tc -s class show dev enp0s8
```

The multi-VM gateway uses campus-wan for NAT, enp0s8 for the student LAN and enp0s3 for host-only management. Use the actual configured WAN and LAN names from /etc/campus/gateway.json if they differ. Verify the default route uses the WAN and that only the gateway has a NAT adapter. For a missing student lease, check the Internal Network name and Cable Connected in VirtualBox. If DNS works but external HTTPS fails, check the student session, quota and the Windows uplink.

If setup stops midway, inspect its first failing command and root-owned configuration. Do not rerun blindly: the script detects an existing gateway.json to avoid replacing networking settings. Restore the pre-install VM snapshot for the cleanest retry. Before removing the firewall, disconnect students; use rollback.sh only in the dedicated VM.

## Student sign-out and stale assets

If Sign out is hidden on a short viewport, scroll the sidebar down to the profile. On narrow screens open the navigation menu. After deploying static updates press Ctrl+Shift+R. Compare the Windows and gateway file hashes using the [update guide](INSTALLATION.md#update-deployed-source).
