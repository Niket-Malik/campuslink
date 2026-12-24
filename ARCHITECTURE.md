# Architecture and packet flow

## Windows demonstration

```mermaid
flowchart LR
  Browser["Windows browser"] -->|HTTPS localhost:8443| App["Flask preview"]
  App --> DB[("Local SQLite database")]
  App --> Offline["OfflineController"]
  Offline --> Refusal["Student authorization disabled"]
```

The preview does not start Linux networking services. Its database and secret are local to the chosen preview instance.

## Linux lab topology

```mermaid
flowchart TD
  Host["Windows administrator"] -.->|"Host-only HTTPS / enp0s3"| GW["Ubuntu gateway"]
  WAN["VirtualBox NAT / campus-wan"] <--> GW
  WAN <--> Internet["Internet via Windows uplink"]
  GW <-->|"LAN enp0s8 / 10.20.30.1"| INT["Internal Network campus-lab"]
  INT --- A["Student A / DHCP / browser"]
  INT --- B["Student B / DHCP / browser"]
```

The controlled one-VM topology uses the following virtual links, with the guest's physical-facing virtual cables disconnected for the traffic run.

```mermaid
flowchart LR
  subgraph Guest["Dedicated Ubuntu guest"]
    A["Student A namespace"] --> Bridge["cp-lan bridge"]
    B["Student B namespace"] --> Bridge
    Bridge --> Gateway["Gateway · 10.20.30.1"]
    Gateway --> WAN["cp-wan · 192.0.2.1"]
    WAN --> Upstream["Upstream namespace · 192.0.2.2"]
  end
```

| Segment | Address / purpose |
|---|---|
| Gateway WAN | VirtualBox NAT DHCP on campus-wan; address depends on adapter |
| Student network | 10.20.30.0/24, isolated Internal Network |
| Gateway LAN | 10.20.30.1/24, router + DNS + HTTPS |
| Student pool | .100–.199, one-hour dnsmasq leases |
| Optional management | Actual host-only subnet; example gateway 192.168.56.10 |
| Offline endpoint | 192.0.2.2 behind gateway cp-wan=192.0.2.1 |

## Components

```mermaid
flowchart TD
  Browser[Student/admin HTTPS browser] --> Nginx[nginx TLS / observed client IP]
  Nginx --> App[Waitress + Flask / user campus]
  App --> DB[(SQLite WAL / sessions, plans, quotas, audit)]
  Worker[One-second accounting worker / user campus] --> DB
  Worker --> Socket[Restricted Unix socket]
  App --> Socket
  Socket --> Controller[Root controller / validated bounded operations]
  Controller --> NFT[nftables sets + named counters + NAT]
  Controller --> TC[tc HTB on LAN and WAN egress]
  Controller --> Bind[DHCP binding + neighbor validation + ARP pin]
  Browser -->|one-second read-only polling| Nginx
```

Flask and worker use the same SQLite write lock (`BEGIN IMMEDIATE`) while collecting counters and changing policy. This serializes concurrent login, plan change, termination and accounting. The root controller never opens the application database or accepts arbitrary commands. Source and networking configuration are root-owned. Server-side session tokens are SHA-256 digests of random bearer tokens; the browser holds a signed cookie with the raw token and a CSRF value.

## Student authentication and quota workflow

```mermaid
flowchart TD
  Login["Student HTTPS sign-in"] --> Valid{"Credentials, plan and binding valid?"}
  Valid -->|No| Deny["Refuse authorization"]
  Valid -->|Yes| Session["Create session and reconcile lease"]
  Session --> Sample["Read packet counters and record deltas"]
  Sample --> Quota{"Quota exhausted?"}
  Quota -->|No| Refresh["Refresh lease and normal shaping"]
  Quota -->|Yes| Policy{"Plan policy"}
  Policy -->|Throttle| Limit["Apply throttle rates"]
  Policy -->|Block| End["End session and revoke grant"]
  Refresh --> Sample
  Limit --> Sample
```

## Access policy

On the LAN, allow only DHCP UDP 67, DNS UDP/TCP 53, HTTP 80 and HTTPS 443 to the gateway. The WAN supplies upstream DNS through dnsmasq. Student IPv6 input and all IPv6 forwarding are denied so IPv6 cannot bypass the IPv4 portal. No external destination is in the pre-authentication walled garden. LAN traffic to unrelated management services is denied.

Upload forwarding requires the LAN ingress interface, correct WAN egress, and a leased `(IPv4, source MAC)` tuple. Download forwarding requires WAN ingress, LAN egress, leased destination IP, established/related connection state, and a per-client counter rule. Every packet is rechecked: there is no generic established-connection accept rule that survives revocation. Other traffic to/from the student LAN drops. No Linux flowtable/offload is configured.

HTTP port 80 from unauthorized clients is redirected to the local nginx listener, which issues a 302 to the fixed HTTPS portal hostname. HTTPS traffic to external websites is blocked until login, never intercepted or redirected using a forged certificate. IPv4 NAT masquerades only the student subnet through the configured WAN. Default policies outside student interfaces are left alone; this is designed for a dedicated VM, not coexistence with arbitrary firewall managers.

## Two correct shaping directions

The nft forward rule sets `skb mark = session id`, before outbound SNAT. `tc` fw filters read that mark after routing/NAT. On WAN egress, the selected HTB class limits client **uploads**. On LAN egress, the selected class limits client **downloads** after reverse NAT. Each direction gets an independent class and fq_codel leaf, with `rate=ceil` for the selected plan. Existing classes are changed only when the policy changes; a one-second counter tick does not recreate queues. Logout removes both filters/classes. Gateway-local traffic uses the default HTB class outside student quota accounting.

## Accounting, rate and enforcement

Named nftables counters `c<ID>_up` and `c<ID>_down` count forwarded IPv4 bytes once, at the accept rule in the respective direction. Rates measure admitted forward-chain IP bytes before egress queues; packets later dropped by an egress queue may already be counted, so receiver iperf throughput is the delivered-rate check. Counts include IP headers, TCP/UDP acknowledgements and retransmissions; Ethernet overhead, local DNS/DHCP/TLS portal, and VM management traffic are excluded. Compare them to **IP-byte** captures, not just iperf payload bytes.

The worker reads cumulative counters roughly once per second. It writes `max(0, current - persisted_baseline)` separately for each direction, along with the new baseline, session totals, period totals and history in one SQLite transaction. Rates are `delta_bytes * 8 / actual_elapsed_seconds / 1e6`, with an unavailable first sample or stale sample; they are never copied from the plan limits. Live APIs return measured Mbps and limits in distinct fields. The browser polls without overlapping requests, waits one second after each response, and stores only 120 graph samples in memory. Polling does not extend the idle timeout.

Each usage sample contributes to both its UTC calendar day and month. The assigned plan selects the applicable total. A boundary-crossing sample is assigned to the period at collection time; maximum timing ambiguity is the sampling interval, increased by load. Block removes authorization; throttle changes both HTB classes to separately configurable rates. A blocked session retains access to local HTTPS. The signed-cookie live endpoint provides the final quota state for up to two minutes, bounded by the absolute session timeout. The user must log in again after a block/reset. A throttled session returns to normal rates automatically in a new period.

There is a short non-atomic boundary between SQLite and Linux policy. The desired DB state is authoritative; the worker retries reconciliation. Leases expire after 20 seconds without refresh. Normal quota delay is one poll interval plus scheduling/subprocess latency; a service outage can keep a previous lease valid up to 20 seconds. Approximate extra IP bytes before normal enforcement are `(down_limit + up_limit) * 1000 / 8 * enforcement_seconds`, plus queue/token bursts and processing delay. At 5 Mbps in each direction, one second can add about 1.25 MB combined. This is not a hard byte-perfect kernel quota.

## Restart behavior and limits

Worker/web restarts preserve counter baselines and totals in SQLite. Controller startup replaces its own table in one nftables transaction, programs the qdisc roots, and then enables IPv4 forwarding. The new table starts with no authorizations and the controller uses a new epoch. The worker restores valid policies. A new epoch counts from zero instead of subtracting an old counter. Final snapshots after revocation capture the stable end of an ordinary session.

An abrupt controller/kernel/VM restart can lose bytes forwarded since the last successful sample. Authorization leases limit failure exposure but do not make counters durable. An unexpected rollback after a kernel policy operation is repaired by reconciliation; a stopped process cannot guarantee instantaneous enforcement. These are documented prototype limits, not claims of exactly-once accounting across power failure. Named counters for ended sessions remain for the current controller epoch to make final reads safe; reset/restart reclaims them. Session IDs above 60,000 require archiving/reinitializing the lab database or extending the classifier design.

## Captive standards

- [RFC 8908](https://www.rfc-editor.org/rfc/rfc8908.html): HTTPS `/api/captive`, `application/captive+json`, observed client identity, `captive`, portal URL and remaining session time. Local trust provisioning is required; this lab does not provide public-PKI interoperability certification.
- [RFC 8910](https://www.rfc-editor.org/rfc/rfc8910.html): dnsmasq advertises the HTTPS API with DHCPv4 option 114. IPv6 RA/DHCPv6 provisioning is intentionally absent because this lab blocks IPv6.
- [RFC 8952](https://www.rfc-editor.org/rfc/rfc8952.html): provisioning, API, enforcement and user portal are separate components of the design.

Common HTTP detection paths are redirected before login. After authorization, probes traverse the real WAN rather than being spoofed successful locally. OS auto-opening depends on OS policy, trusted certificates and probe behavior; the manual URL always remains the reliable fallback.


## Database relationships

SQLite models student accounts and plans separately from session state. The accounting worker records session usage and period totals; the audit trail records operator and automated events.

```mermaid
erDiagram
    PLANS o|--o{ USERS : assigned_to
    USERS ||--o{ SESSIONS : opens
    USERS ||--o{ QUOTA_PERIODS : accumulates
    SESSIONS ||--o{ USAGE_RECORDS : records
```

See campus/schema.sql for the complete schema, including roles, login attempts, audit logs and configuration.
