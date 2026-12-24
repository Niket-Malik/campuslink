# Installation and operations

The original demonstration uses a dedicated Ubuntu gateway, two student VMs and a Windows administrator browser. Only the gateway has a NAT uplink. Students use the internal network **campus-lab** exclusively. A separate host-only link connects Windows to the admin portal.

The project owner reports that final manual live acceptance of all implemented application and gateway functions passed. See [testing and verification](TESTING.md) for the recorded scope and evidence boundaries.

## Before you begin

| Software | Where | Download / purpose |
| --- | --- | --- |
| VirtualBox | Windows host | [Official Windows hosts installer](https://www.virtualbox.org/wiki/Downloads) |
| Ubuntu Server 24.04 LTS | Gateway VM | [Official live-server ISO](https://releases.ubuntu.com/24.04/) for amd64 |
| Xubuntu 24.04 LTS or Ubuntu Desktop 24.04 LTS | Student VMs | [Xubuntu downloads](https://xubuntu.org/download/) or [Ubuntu ISO releases](https://releases.ubuntu.com/24.04/), amd64 desktop ISO |
| Git (optional) | Windows host | [Git for Windows](https://git-scm.com/download/win) |
| OpenSSH client | Windows host | Included as an optional Windows feature; needed for scp transfer |
| Python 3.12 | Ubuntu gateway | Supplied by Ubuntu 24.04; setup installs its virtual environment support |
| Python 3.12–3.14 | Windows host | Required only for the [Windows preview](docs/WINDOWS_SETUP.md) |

For three graphical VMs, budget roughly 16 GB host RAM, hardware virtualization, and at least 80 GB free storage as a planning recommendation. Actual requirements depend on guest desktops and disk usage. The earlier 1 GiB gateway / two-vCPU namespace run completed core packet tests but encountered stability problems. The earlier inspected gateway had 1 GiB and two vCPUs; Student B had approximately 5 GiB and two vCPUs. These observations establish no stable minimum for all three VMs running together.

### Obtain the source

Clone the CampusLink repository from GitHub using the command below. Alternatively choose **Code → Download ZIP**, extract to a folder you own and open PowerShell there.

**Windows host — PowerShell**

```powershell
git clone https://github.com/Niket-Malik/campuslink.git campus-portal
Set-Location campus-portal
```

The project root contains README.md, requirements.txt, campus/, gateway/, deploy/ and scripts/. Run subsequent Windows transfer commands here.

## 1. First-time VirtualBox configuration

Install VirtualBox from [Oracle](https://www.virtualbox.org/wiki/Downloads) and download [Ubuntu Server 24.04 LTS](https://releases.ubuntu.com/24.04/). Windows needs enough free RAM and disk space for all VMs and the host OS. Enable hardware virtualization in firmware if needed. A working Windows Internet connection supplies the gateway NAT uplink.

| VM | Suggested allocation | Network |
| --- | --- | --- |
| campus-gateway | 2 GiB RAM, 2 vCPUs, 30 GB dynamic disk | Adapter 1 Host-only, adapter 2 Internal Network, adapter 3 NAT |
| student-a | 2–4 GiB RAM for a lightweight graphical desktop, 2 vCPUs, 20 GB dynamic disk | Adapter 1 Internal Network only |
| student-b | 2–4 GiB RAM for a lightweight graphical desktop, 2 vCPUs, 20 GB dynamic disk | Adapter 1 Internal Network only |

These are starting allocations, not measured minimums. Stop if the host or guest becomes unstable. The [namespace fallback](#7-one-vm-namespace-fallback) uses one VM for controlled packet tests.

In VirtualBox Manager, choose **New** for each VM, select its installation ISO, allocate resources and create a dynamic disk. Install Ubuntu Server on the gateway disk and a browser-capable Linux desktop on each student disk. Choose a dynamically allocated VDI disk, skip unattended installation if you want to follow the installer manually, and select the default guided disk layout **inside the VM virtual disk**. During Ubuntu installation set the hostnames to campus-gateway, student-a and student-b respectively. Create a local operator account with a unique password, select the appropriate keyboard/time zone, and complete the installation. On a fresh student VM, install the desktop and browser using installation media. If temporary NAT is necessary for installing packages, disconnect it and configure the final Internal Network before starting CampusLink or testing student access. Eject installation media after installation, reboot and sign in with the OS account. The gateway OS account uses sudo for setup. The application accounts are created separately in section 3. Install OpenSSH Server on the gateway if using the SSH transfer below.

If no host-only network exists, create a dedicated one in VirtualBox **Tools → Network → Host-only Networks**. Set its IPv4 address to 192.168.56.1/24 and disable its DHCP server. Use an unused subnet if that range conflicts with an existing network, and substitute the verified addresses throughout.

With the VMs powered off, open **Settings → Network**.

- Gateway adapter 1: select the existing Host-only network, with host address 192.168.56.1/24. Leave **Cable Connected** unchecked until the management firewall is configured. Use the verified host address and a free gateway address if your subnet differs.
- Gateway adapter 2: **Internal Network**, name **campus-lab**, cable connected.
- Gateway adapter 3: **NAT**, cable connected. No inbound port forwards are needed for portal access.
- Student A and Student B adapter 1: attachment mode **Internal Network**, internal network name **campus-lab**, cable connected. Disable all other adapters. Do not attach students to NAT, bridged or host-only networks.

Confirm actual Linux device names with `ip -br link`. VirtualBox adapter numbers can map to different Linux names.

| Gateway link | Original Linux name | Address |
| --- | --- | --- |
| Host-only management | enp0s3 | 192.168.56.10/24 |
| Internal student LAN | enp0s8 | 10.20.30.1/24 |
| NAT WAN | campus-wan | DHCP from VirtualBox |

Host-only management has no default route. The NAT adapter supplies the default route. VirtualBox NAT may also reach networks accessible to the host; use only authorized destinations and keep the lab dedicated.

## 2. Prepare Ubuntu and install CampusLink

Boot the gateway and sign in at its console. Check the OS, interfaces and route.

**Ubuntu gateway VM — Terminal**

```bash
cat /etc/os-release
free -h
ip -br link
ip -br addr
ip route
```

On Ubuntu Server with systemd-networkd, give the NAT interface a stable name. Create the configuration directory with `sudo mkdir -p /etc/systemd/network` if needed. Identify adapter 3 by its MAC in VirtualBox **Settings → Network → Advanced** and compare with `ip -br link`. Use `sudoedit` to create `/etc/systemd/network/10-campus-wan.link`, replacing the placeholder with its actual lowercase colon-separated MAC.

**Ubuntu gateway VM — Configuration file content**

```ini
[Match]
MACAddress=<adapter-3-mac>
[Link]
Name=campus-wan
```

Create `/etc/systemd/network/00-campus-wan.network` with `sudoedit`.

**Ubuntu gateway VM — Configuration file content**

```ini
[Match]
Name=campus-wan
[Link]
RequiredForOnline=routable
[Network]
DHCP=ipv4
IPv6AcceptRA=no
```

Reboot the gateway from its console to apply the name. Check `ip -br link` and `ip route`. The default route must use `campus-wan`. Inspect `/etc/netplan/` for conflicting interface names or DHCP settings before continuing. Apply these settings only to the dedicated guest.

Transfer source from Windows. One option is SSH over a **temporary loopback-only** VirtualBox NAT port forward on gateway adapter 3. In Ubuntu run `sudo apt-get update` and `sudo apt-get install openssh-server` if SSH is needed. In VirtualBox NAT advanced settings add TCP host IP 127.0.0.1, host port 2222, guest port 22, with guest IP blank. Verify the SSH host key through the guest console before accepting it. Remove the rule after transfer.

From the project root in **Windows PowerShell**:

**Windows host — PowerShell**

```powershell
$guestUser = Read-Host 'Ubuntu username'
$archive = Join-Path $env:TEMP 'campuslink-source.tar.gz'
tar.exe --exclude='__pycache__' -czf $archive campus gateway deploy scripts requirements.txt
scp -P 2222 $archive "${guestUser}@127.0.0.1:campuslink-source.tar.gz"
```

In the **Ubuntu gateway**:

**Ubuntu gateway VM — Terminal**

```bash
mkdir -p ~/campus-portal
tar -xzf ~/campuslink-source.tar.gz -C ~/campus-portal
cd ~/campus-portal
ip -br link
ip route
sudo env WAN=campus-wan LAN=enp0s8 bash scripts/setup.sh
```

Confirm `CONFIGURE CAMPUS LAB` when prompted. Setup installs Python/venv, nginx, dnsmasq, nftables, iproute2, OpenSSL, SQLite tools, curl, iperf3, tcpdump, BusyBox and CA certificates. It creates the `campus` service user, installs runtime files under `/opt/campus`, stores root-owned settings and TLS in `/etc/campus` and initializes `/var/lib/campus/portal.sqlite`. Setup owns the selected interfaces' traffic-control roots. Take a VM snapshot before installation. The default LAN is 10.20.30.1/24 and DHCP leases are 10.20.30.100–199.

Remove the temporary SSH port forward after transferring the source and public CA. If using SSH for the CA, stage it as described in section 4 and run `scp -P 2222 "${guestUser}@127.0.0.1:campus-ca.crt" .` in Windows PowerShell while the loopback forward is enabled. Never copy local databases, secrets or private keys from the Windows preview into the gateway.

## 3. Create credentials securely

In the **Ubuntu gateway**, run once. Choose a unique password for each account at the private prompts.

**Ubuntu gateway VM — Terminal**

```bash
sudo -i
cd /opt/campus
set -a
source /etc/campus/portal.env
set +a
runuser -u campus --preserve-environment -- .venv/bin/python -m campus.manage create-admin --username admin --name 'Lab Administrator'
runuser -u campus --preserve-environment -- .venv/bin/python -m campus.manage create-student --username student-a --name 'Student A' --plan 1
runuser -u campus --preserve-environment -- .venv/bin/python -m campus.manage create-student --username student-b --name 'Student B' --plan 2
exit
```

Passwords must be 12–72 UTF-8 bytes. The initializer creates starter plans. The admin portal can create additional users and plans or reset passwords.

## 4. Configure Windows management access

Keep gateway adapter 1 disconnected until the management firewall is enabled. These steps assume adapter 1 is `enp0s3`, Windows is 192.168.56.1 and the gateway management IP is 192.168.56.10. Substitute verified values for a different host-only subnet.

1. Restrict management ingress before connecting the cable. Use `sudoedit /etc/campus/management.nft` to create the file with the following rules, replacing the interface and host address as needed.

**Ubuntu gateway VM — Configuration file content**

```nft
table inet campus_management {
 chain input {
  type filter hook input priority -20; policy accept;
  iifname "enp0s3" ip saddr 192.168.56.1 tcp dport 443 accept
  iifname "enp0s3" drop
 }
 chain forward {
  type filter hook forward priority -20; policy accept;
  iifname "enp0s3" drop
  oifname "enp0s3" drop
 }
}
```

2. Use `sudoedit /etc/campus/management-firewall.sh` to save the following script.

**Ubuntu gateway VM — Configuration file content**

```sh
#!/bin/sh
set -eu
if nft list table inet campus_management >/dev/null 2>&1; then
  nft delete table inet campus_management
fi
nft -f /etc/campus/management.nft
```

3. Set the script permissions with `sudo chmod 0700 /etc/campus/management-firewall.sh`. Use `sudoedit /etc/systemd/system/campus-management-firewall.service` to save the unit and enable it before configuring the address.

**Ubuntu gateway VM — Configuration file content**

```ini
[Unit]
Description=Restrict CampusLink host-only management access
DefaultDependencies=no
After=local-fs.target
Before=network-pre.target shutdown.target
Wants=network-pre.target
Conflicts=shutdown.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh /etc/campus/management-firewall.sh
[Install]
WantedBy=multi-user.target
```

**Ubuntu gateway VM — Terminal**

```bash
sudo systemctl daemon-reload
sudo nft -c -f /etc/campus/management.nft
sudo systemctl enable --now campus-management-firewall.service
```

4. Use `sudoedit /etc/systemd/network/00-campus-management.network` to save the following configuration. It assigns no default route. Reload networkd for this interface and connect its VirtualBox cable.

**Ubuntu gateway VM — Configuration file content**

```ini
[Match]
Name=enp0s3
[Link]
RequiredForOnline=no
[Network]
Address=192.168.56.10/24
DHCP=no
LinkLocalAddressing=no
IPv6AcceptRA=no
ConfigureWithoutCarrier=yes
```

**Ubuntu gateway VM — Terminal**

```bash
sudo networkctl reload
sudo networkctl reconfigure enp0s3
ip -br addr
ip route
sudo nft list table inet campus_management
sudo openssl x509 -in /etc/campus/tls/campus-ca.crt -noout -fingerprint -sha256
```

5. On the gateway, stage the public certificate with `sudo install -m 0644 /etc/campus/tls/campus-ca.crt ~/campus-ca.crt`. Copy only the public `campus-ca.crt` to Windows using an authenticated transfer and compare its SHA-256 fingerprint with the gateway output. To compare the PEM file bytes without OpenSSL on Windows, run `sha256sum ~/campus-ca.crt` on the gateway and `Get-FileHash .\campus-ca.crt -Algorithm SHA256` in PowerShell after copying. Import the verified CA into the Windows Current User trusted root store. For example, run `certutil -user -addstore Root .\campus-ca.crt` in PowerShell. Never copy the CA private key.
6. Run `sudo bash /opt/campus/scripts/add-management-cert.sh 192.168.56.10` in Ubuntu to include the verified management IP in the portal certificate. After connecting the host-only cable in section 5, open `https://192.168.56.10/admin/login` in Windows. Use the actual management IP if different. No Windows hosts entry or special browser profile is needed.


## 5. Trust HTTPS and connect students

On the **gateway**, inspect the public CA fingerprint.

**Ubuntu gateway VM — Terminal**

```bash
sudo openssl x509 -in /etc/campus/tls/campus-ca.crt -noout -fingerprint -sha256
```

Copy only `campus-ca.crt` to each student VM through an authenticated transfer or a temporary shared folder. Compare the fingerprint before trusting it. Never copy private keys. To import on an Ubuntu student, from the directory containing the public certificate:

**Student VM — Terminal**

```bash
sudo cp campus-ca.crt /usr/local/share/ca-certificates/campus-lab.crt
sudo update-ca-certificates
```

If Firefox uses its own trust store, import the verified CA under **Settings → Privacy & Security → Certificates → Authorities**. Do not bypass TLS warnings. The Windows host also needs the verified CA in its Current User trusted roots as described above.

Connect the gateway's host-only cable after the firewall is enabled. Start both student VMs. In each student terminal check:

**Student VM — Terminal**

```bash
ip -4 addr
ip route
getent hosts portal.campus.test
```

The default gateway and DNS server should be 10.20.30.1. A DHCP lease should be within 10.20.30.100–199. If no lease appears, inspect the student's NetworkManager device/profile with nmcli device status and nmcli connection show, then activate the listed Ethernet profile. Before authorization, the portal should be reachable while new public HTTPS connections fail. After successful sign-in, test an authorized endpoint with curl -I --max-time 10 https://example.com in the student terminal. The previous Student B run returned HTTP 200. Open **https://portal.campus.test/student/login** in each student browser and sign in with its assigned account. Open **https://192.168.56.10/admin/login** in the Windows browser and sign in as administrator.

## 6. Running CampusLink After Initial Setup

### Daily startup checklist

Before starting each student VM, verify that Adapter 1 is attached to Internal Network **campus-lab**, Cable Connected is checked, and additional adapters are disabled. Configure an incorrect adapter while the corresponding VM is powered off.

- Open VirtualBox Manager with sufficient free memory and a working host uplink.
- Start campus-gateway, then check the admin portal. Start student-a and student-b once the gateway is ready.
- Use the previously created portal accounts. OS login is only necessary to use the VM desktop or troubleshoot the gateway.
- Certificates, packages, database, user accounts and adapter configuration persist across normal shutdowns.

### Start an already configured lab

1. Start the gateway VM and wait for Ubuntu to boot. Enabled services start automatically.
2. Open the Windows admin URL above. Start the student VMs and open the student URL inside each VM.
3. Sign in with the assigned credentials. An active plan and matching DHCP binding are required for Internet access.

To verify readiness or diagnose startup, sign in at the gateway console and inspect:

**Ubuntu gateway VM — Terminal**

```bash
ip -br addr
ip route
sudo systemctl status campus-network campus-dns campus-controller campus-web campus-accounting nginx --no-pager
sudo bash /opt/campus/scripts/check-network.sh
```

Expect the LAN address 10.20.30.1, default route via campus-wan, active services and a successful controller/accounting health check. After diagnosing the issue, start stopped services with `sudo bash /opt/campus/scripts/start.sh`. See [Troubleshooting](TROUBLESHOOTING.md).

### Demonstrate and stop

Use the admin portal to assign plans and view live sessions. In a student VM, sign in and open an external site. Observe usage and rates on the dashboard. Change a plan or terminate a session in the admin portal and check the student's new external request. For controlled shaping and quota demonstrations, follow the [demonstration walkthrough](DEMO_GUIDE.md). External connectivity depends on the Windows uplink.

Sign out of student sessions when finished. To stop gateway services deliberately:

**Ubuntu gateway VM — Terminal**

```bash
sudo bash /opt/campus/scripts/stop.sh
```

This revokes grants and leaves student forwarding blocked. nginx and the LAN remain available. Shut down student VMs normally, then shut down Ubuntu normally. On the next use, start the gateway and students as above. If services were stopped without rebooting, run `sudo bash /opt/campus/scripts/start.sh`. Do not rerun installation.

### Update deployed source

Take a VM snapshot and a consistent database backup before updates. Transfer a fresh runtime archive using the loopback-only SSH method in section 2, or another authenticated transfer. The installed source is root-owned in `/opt/campus`. In the gateway, extract into a new staging directory, inspect it and back up the database and configuration.

**Ubuntu gateway VM — Terminal**

```bash
stage=$(mktemp -d ~/campuslink-update.XXXXXX)
tar -xzf ~/campuslink-source.tar.gz -C "$stage"
sudo bash /opt/campus/scripts/stop.sh
sudo sqlite3 /var/lib/campus/portal.sqlite ".backup '/root/campuslink-before-update.sqlite'"
sudo cp -a /etc/campus /root/campuslink-config-before-update
sudo tar -czf /root/campuslink-runtime-before-update.tar.gz -C /opt/campus campus gateway deploy scripts requirements.txt
sudo cp -a "$stage"/{campus,gateway,deploy,scripts,requirements.txt} /opt/campus/
sudo chown -R root:root /opt/campus/campus /opt/campus/gateway /opt/campus/deploy /opt/campus/scripts /opt/campus/requirements.txt
sudo /opt/campus/.venv/bin/pip install -r /opt/campus/requirements.txt
```

Review release changes before updating. If service unit definitions changed, install the reviewed units and reload systemd. For the standard multi-VM deployment:

**Ubuntu gateway VM — Terminal**

```bash
sudo install -m 0644 /opt/campus/deploy/campus-{controller,dns,web,accounting}.service /etc/systemd/system/
sudo systemctl daemon-reload
```

Preserve site-specific unit drop-ins. Initialize the schema using the existing environment, then start and check:

**Ubuntu gateway VM — Terminal**

```bash
sudo -i
cd /opt/campus
set -a
source /etc/campus/portal.env
set +a
runuser -u campus --preserve-environment -- .venv/bin/python -m campus.manage init
bash scripts/start.sh
bash scripts/check-network.sh
exit
```

Verify updated files by comparing SHA-256 hashes on both systems. For example:

**Windows host — PowerShell**

```powershell
Get-FileHash campus/static/app.css -Algorithm SHA256
```

**Ubuntu gateway VM — Terminal**

```bash
sha256sum /opt/campus/campus/static/app.css
```

Matching hashes confirm that specific file is synchronized; compare additional changed files as needed. Reload the browser with Ctrl+Shift+R for static asset changes.

Keep `/etc/campus` and `/var/lib/campus` intact. If an update fails, keep student traffic stopped and restore the snapshot or matching runtime/database/configuration backup. Remove the temporary SSH forward after transfer. Review removed or renamed files in the staging diff before deploying a version that changes the file layout.

### Remove the lab

Power off students before running `sudo bash /opt/campus/scripts/rollback.sh` in the dedicated gateway. Confirm `ROLLBACK` only when ready. The script removes CampusLink networking and restores recorded forwarding settings, while preserving data and certificates. It cannot restore pre-existing custom traffic-control roots. A pre-install snapshot is the safest full restoration.

## 7. One-VM namespace fallback

This is a separate controlled acceptance topology. Two Linux network namespaces and a synthetic upstream replace the separate student VMs. The synthetic endpoint is 192.0.2.2 on `cp-wan`, and the student bridge is `cp-lan`. It does not provide public Internet access.

On a fresh dedicated Ubuntu guest, transfer the source as above. Stage packages while NAT is connected, then create the virtual links and install:

**Ubuntu gateway VM — Terminal**

```bash
cd ~/campus-portal
sudo apt-get update
sudo apt-get install -y iproute2 iperf3
sudo bash scripts/namespace-lab.sh
sudo bash scripts/offline-endpoint.sh
sudo env LAN=cp-lan WAN=cp-wan bash scripts/setup.sh
```

Create synthetic accounts using section 3. Disconnect the guest NAT cable before controlled traffic tests. Request leases:

**Ubuntu gateway VM — Terminal**

```bash
sudo ip netns exec student-a busybox udhcpc -n -q -O 114 -i eth0 -s /opt/campus/scripts/udhcpc.sh
sudo ip netns exec student-b busybox udhcpc -n -q -O 114 -i eth0 -s /opt/campus/scripts/udhcpc.sh
sudo ip netns exec student-a curl --cacert /etc/campus/tls/campus-ca.crt https://portal.campus.test/api/captive
sudo bash /opt/campus/scripts/check-network.sh
```

Use the [live runner walkthrough](DEMO_GUIDE.md#automated-live-acceptance) with endpoint 192.0.2.2 and the lab CA. Namespace links are transient. After reboot recreate the links and upstream before starting services, then request leases again. Disable CampusLink service autostart for this fallback if no boot unit recreates the links. Stop services before `sudo bash /opt/campus/scripts/namespace-lab.sh down` and `sudo bash /opt/campus/scripts/offline-endpoint.sh down`. Keep this topology separate from the NAT-connected multi-VM deployment.

## Windows portal preview

The Windows preview has its own SQLite database and does not manage the live gateway. Follow [Windows setup](docs/WINDOWS_SETUP.md) for initialization and local HTTPS.

With OpenSSL 3 on PATH, you can create a separate, short-lived preview CA and leaf certificate from the project root:

**Windows host — PowerShell**

```powershell
New-Item -ItemType Directory -Force instance | Out-Null
@'
[req]
distinguished_name = subject
[subject]
'@ | Set-Content -Encoding ascii instance/openssl.cnf
openssl req -config instance/openssl.cnf -x509 -newkey rsa:2048 -nodes -days 7 -sha256 -subj "/CN=CampusLink Preview CA" -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout instance/preview-ca.key -out instance/preview-ca.crt
openssl req -config instance/openssl.cnf -new -newkey rsa:2048 -nodes -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost" -addext "extendedKeyUsage=serverAuth" -keyout instance/localhost.key -out instance/localhost.csr
openssl x509 -req -in instance/localhost.csr -CA instance/preview-ca.crt -CAkey instance/preview-ca.key -CAcreateserial -copy_extensions copy -days 7 -sha256 -out instance/localhost.crt
openssl verify -CAfile instance/preview-ca.crt instance/localhost.crt
```

Import your own `instance/preview-ca.crt` into Windows Current User → Trusted Root Certification Authorities, then reopen the browser. This grants trust to certificates issued by that CA for the current Windows user. Keep its private key local and remove the CA from the trust store after the preview. The command in the README starts the preview on `https://localhost:8443`.

The production-style lab uses nginx to terminate TLS and Waitress on loopback. The local preview uses Flask's development server, serves admin features, and refuses student network authorization.
