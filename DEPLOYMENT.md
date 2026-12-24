# Physical deployment considerations

Primary deployment is the local isolated VirtualBox lab. Final live functionality passed according to the project owner. The published source supports lab demonstrations. No institutional or public Internet-facing gateway deployment was performed. See [testing and verification](TESTING.md) for the recorded evidence and limitations.

A physical installation places the Ubuntu gateway between an upstream router and an isolated student VLAN or access-point uplink. WAN points to the upstream router; LAN supplies DHCP/DNS and routes clients through nftables/HTB. A separate management VLAN/workstation reaches nginx for administration. The application logic and schema remain the same; root-owned gateway.json changes the actual interface names/subnet. Disable AP routing/NAT/DHCP, avoid parallel client Internet routes, and ensure all intended traffic crosses the gateway.

Before using real users:

- Obtain institutional authorization, define acceptable use, data retention, privacy notices and recovery procedures.
- Replace the locally provisioned CA with a properly trusted institutional/public certificate and owned DNS name. Provision CAPPORT HTTPS trust and a suitable pre-auth walled garden for certificate validation where required.
- Enforce AP client isolation, private VLANs and switch protections. MAC/IP identity is not sufficient for hostile multi-user deployments; use 802.1X or equivalent secure identity.
- Size physical CPU/NICs and upstream capacity from real concurrent load tests. The implementation's 200-client policy limit is a validation cap, not a measured capacity claim. SQLite plus serialized one-second policy work is deliberately simple for this academic lab.
- Monitor worker heartbeat, lease refresh, controller errors, disk usage, TLS expiry, client latency and packet drops. Alert on abnormal interval lengths and quota overshoot.
- Back up SQLite consistently using its online backup API (not a live file copy omitting WAL). Encrypt/restrict backups and test restoration. Back up root configuration and certificate materials separately.
- Provide patching, administrator recovery, log rotation/retention, secret rotation and physical console access.
- Design HA deliberately: this single-gateway prototype has no replication, stateful failover, durable kernel counter journal or redundant uplink. A production design needs shared identity, consistent quota state, policy reconciliation, conntrack strategy and carefully tested fail-closed behavior.
- Specify IPv6 support or continue denying it throughout the access network; do not accidentally introduce an IPv6 bypass via RA or another router.

The development scripts own their selected interfaces' tc roots and assume a dedicated gateway. They are not a safe drop-in installer for an already shared institutional firewall. Adapt and review configuration in a staging network first.
