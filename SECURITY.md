# Security design and limits

Run only in the authorized isolated local lab. No script targets a real campus network or automates bypass attacks.

## Identity and application controls

Passwords are bcrypt hashes. Setup prompts, never ships a default account password. Student password resets end existing sessions. A random environment secret signs browser cookies; session bearer tokens are random and stored in SQLite only as SHA-256 digests. Protected pages validate the server record, role, enabled status, observed IP, idle timeout and absolute timeout. The live API allows a two-minute read-only grace period after student quota blocking or administrative termination. Logout, password reset and account disabling immediately remove that API access. A student cannot call admin pages/actions/APIs. Admin login does not create a network grant. One active session per user and student IP prevents overlapping policy ownership.

All modifying forms require CSRF tokens; cookies are Secure, HttpOnly, SameSite=Lax. POSTs over HTTP are rejected. HTML is escaped by Jinja, queries use placeholders, and forms validate bounded lengths/numeric enums. The application sends CSP, no-frame, no-sniff, same-origin referrer and no-store headers. Login attempts are limited per IP (15 per ten minutes), with a five-failure account cooldown of five minutes. Unknown-account checks also execute bcrypt. Rate limiting and session validation are database-backed across worker processes.

Waitress trusts the forwarded HTTPS scheme from loopback. The Flask proxy boundary accepts a validated `X-Real-IP` from that HTTPS proxy request; nginx overwrites it using the TCP peer and strips incoming X-Forwarded-For. Waitress binds only to 127.0.0.1:8000. Do not expose it directly or add another proxy without reviewing the trust boundary. All admin/student forms post to trusted HTTPS. The local CA is provisioned out of band and never distributed with its private key. Remove the trusted lab root after evaluation. HTTPS destinations on the Internet are never transparently intercepted.

## Privilege boundary

The web and accounting service run as `campus`, with root-owned source, no shell login, restricted filesystem writes and no new privileges. The root controller exposes only snapshot, binding and reconcile operations on `/run/campus/controller.sock`, owned root:campus mode 0660 in a restricted directory. It validates private /24 addresses, bounded rates/session IDs, exact request fields and a maximum of 200 policies; it uses subprocess argument arrays, never shell command interpolation. The root configuration selects interfaces and cannot be modified by the web user.

Compromise of the web user still permits policy changes for validated clients within this lab; the socket is a restricted capability, not a complete defense against app compromise. Keep the gateway dedicated, patch packages, and do not share membership in group campus. Systemd capability restrictions reduce root service powers; networking configuration remains inherently privileged.

## Device identity, ARP and bypass defense

Before authorization, IP must be in the LAN, dnsmasq must have an unexpired matching lease (or a root-configured static binding), and the observed neighbor MAC must agree. Upload filtering matches both IP and source MAC. The controller pins its neighbor entry while authorized and removes that pin after revocation. A lost client binding is revoked independently while valid grants are refreshed. Download forwarding is constrained to the lease destination and established/related flows. No independent NAT/bridged client adapters are allowed. IPv6 forwarding/input from the student interface is denied. Authorization sets expire after 20 seconds without refresh; connection-tracking state alone cannot keep Internet access alive.

MAC addresses are **not cryptographic identities**. A same-L2 adversary who clones an authorized IP and MAC can impersonate the network identity even without the victim's browser token. Pinning the gateway's ARP cache does not protect each student's ARP cache and does not stop peer-to-peer traffic on a shared VirtualBox Internal Network. DHCP itself is not authenticated. Static ARP on clients can reduce gateway impersonation in the lab, but may break if virtual adapters change.

Production requires AP client isolation/private VLANs, DHCP snooping/dynamic ARP inspection/IP source guard on managed switching, and preferably 802.1X/EAP-TLS or equivalent cryptographic network access. A gateway alone cannot enforce L2 isolation between peers on the same unmanaged switch. This project documents those limits rather than claiming DHCP/MAC checks defeat cloning.

Safe local checks: show that a request outside the subnet is rejected; compare lease and neighbor tables; verify unexpected LAN ports/IPv6 fail; verify no authorized tuple means no forwarding; verify replaying an old browser cookie after revocation cannot regain access. Record those checks using isolated snapshots and authorized clients.

## Accounting and availability limitations

SQLite state and Linux policies are reconciled, not a distributed atomic transaction. Leases fail closed after a bounded delay during worker/controller failure. Unsampled bytes can be lost on abrupt controller/kernel power failure. An unavailable backend or kernel operation must never be reported as measured zero throughput. UI rates are null when stale; quotas may overshoot between samples. Audit records contain usernames/IPs and administrative metadata, never passwords, secrets or tokens. Restrict backups and set retention policies before real deployment.

The local prototype has no administrator self-service recovery or public password reset. Use the root console to add another admin via the secure CLI. SQL-level administrative recovery must be performed only by the authorized operator with a backup. Do not weaken cookie/CSRF/TLS controls to make a demo easier.
