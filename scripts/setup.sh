#!/usr/bin/env bash
# Purpose: provisions the dedicated Ubuntu gateway VM for the campus lab.
# This script installs the gateway services, DNS, TLS, and traffic-control configuration required for the isolated environment.
# It is responsible for validating inputs, installing dependencies, and configuring systemd/nginx.

set -euo pipefail
trap 'echo "Setup failed near line $LINENO. Review the command output and service journals before retrying." >&2' ERR
[[ $EUID == 0 ]] || { echo 'Run with sudo inside the dedicated Ubuntu gateway.'; exit 1; }
cd "$(dirname "$0")/.."
[[ $(uname -s) == Linux ]] || exit 1
source /etc/os-release
[[ ${ID:-} == ubuntu ]] || { echo 'Supported setup target: Ubuntu Server 24.04.'; exit 1; }
WAN=${WAN:-enp0s3}; LAN=${LAN:-enp0s8}; GATEWAY=${GATEWAY:-10.20.30.1}; SUBNET=${SUBNET:-10.20.30.0/24}
export WAN LAN GATEWAY SUBNET
python3 - <<'PY'
import os
from gateway.controller import validate_config
validate_config({k.lower():os.environ[k] for k in ('WAN','LAN','GATEWAY','SUBNET')})
PY
ip link show "$LAN" >/dev/null; ip link show "$WAN" >/dev/null
[[ $WAN != "$LAN" ]] || exit 1
echo "DEDICATED LAB VM ONLY. This installs services, enables forwarding, adds $GATEWAY/24 on $LAN,"
echo "owns the tc egress roots on $LAN and $WAN, and creates its own nftables table."
echo 'Existing custom tc roots cannot be restored automatically. Do not run on a shared gateway.'
read -r -p 'Type CONFIGURE CAMPUS LAB to continue: ' answer
[[ $answer == 'CONFIGURE CAMPUS LAB' ]] || exit 1
if [[ -e /etc/campus/gateway.json ]]; then
 if systemctl is-enabled --quiet campus-controller && systemctl is-enabled --quiet campus-network; then
  echo 'Installation already exists. Use start.sh; review gateway.json to change interfaces.'; exit 0
 fi
 echo 'Existing gateway configuration has disabled or incomplete services. Review the installation or restore the lab VM snapshot.' >&2
 exit 1
fi
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y python3-venv python3-pip nftables iproute2 dnsmasq-base nginx openssl iperf3 curl tcpdump sqlite3 busybox ca-certificates
id campus >/dev/null 2>&1 || useradd --system --home /var/lib/campus --shell /usr/sbin/nologin campus
install -d -m 0750 -o root -g campus /etc/campus
install -d -m 0700 -o campus -g campus /var/lib/campus
install -d -m 0755 /var/lib/misc /opt/campus
if [[ $(pwd -P) != /opt/campus ]]; then
 tar --exclude=__pycache__ -cf - campus gateway deploy scripts requirements.txt | tar -xf - -C /opt/campus
fi
cd /opt/campus
chown -R root:root /opt/campus
chmod 0755 scripts/*.sh scripts/*.py
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
python3 - <<'PY'
import json,os,secrets
from pathlib import Path
p=Path('/etc/campus')
(p/'gateway.json').write_text(json.dumps({k.lower():os.environ[k] for k in ('WAN','LAN','GATEWAY','SUBNET')},indent=2))
(p/'previous-forwarding').write_text(Path('/proc/sys/net/ipv4/ip_forward').read_text())
(p/'previous-ipv6').write_text(Path('/proc/sys/net/ipv6/conf/'+os.environ['LAN']+'/disable_ipv6').read_text())
(p/'portal.env').write_text('PORTAL_SECRET='+secrets.token_hex(32)+'\nPORTAL_DATABASE=/var/lib/campus/portal.sqlite\nPORTAL_URL=https://portal.campus.test\nTRUST_LOCAL_PROXY=1\n')
PY
chown root:campus /etc/campus/portal.env
chmod 0640 /etc/campus/portal.env
# Only our interface address is persisted. No netplan files are replaced.
cat > /etc/campus/network-up.sh <<EOF
#!/usr/bin/env bash
set -euo pipefail
ip link set '$LAN' up
ip address replace '$GATEWAY/24' dev '$LAN'
sysctl -w net.ipv6.conf.$LAN.disable_ipv6=1
EOF
chmod 0700 /etc/campus/network-up.sh
cat > /etc/systemd/system/campus-network.service <<'EOF'
[Unit]
Description=Campus isolated LAN address
Before=campus-dns.service campus-controller.service nginx.service
After=network-online.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/etc/campus/network-up.sh
[Install]
WantedBy=multi-user.target
EOF
python3 - <<'PY'
import ipaddress,os
from pathlib import Path
net=ipaddress.ip_network(os.environ['SUBNET']); ip=os.environ['GATEWAY']; lan=os.environ['LAN']
Path('/etc/campus/dnsmasq.conf').write_text(f'''interface={lan}
bind-dynamic
listen-address={ip}
except-interface=lo
dhcp-authoritative
dhcp-range={net.network_address+100},{net.network_address+199},255.255.255.0,1h
dhcp-option=option:router,{ip}
dhcp-option=option:dns-server,{ip}
dhcp-option=114,https://portal.campus.test/api/captive
dhcp-leasefile=/var/lib/misc/dnsmasq.leases
address=/portal.campus.test/{ip}
server=1.1.1.1
server=9.9.9.9
domain-needed
bogus-priv
stop-dns-rebind
''')
PY
bash scripts/create-certs.sh
cat > /etc/nginx/conf.d/campus.conf <<EOF
server {
 listen $GATEWAY:80 default_server;
 server_name _;
 return 302 https://portal.campus.test/student/login;
}
server {
 listen 443 ssl;
 server_name portal.campus.test;
 ssl_certificate /etc/campus/tls/portal.crt;
 ssl_certificate_key /etc/campus/tls/portal.key;
 ssl_protocols TLSv1.2 TLSv1.3;
 client_max_body_size 32k;
 add_header Strict-Transport-Security "max-age=86400" always;
 location / {
  proxy_pass http://127.0.0.1:8000;
  proxy_set_header Host portal.campus.test;
  proxy_set_header X-Real-IP \$remote_addr;
  proxy_set_header X-Forwarded-Proto https;
  proxy_set_header X-Forwarded-For "";
 }
}
EOF
install -m 0644 deploy/campus-*.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now campus-network.service
nginx -t
set -a; source /etc/campus/portal.env; set +a
runuser -u campus --preserve-environment -- .venv/bin/python -m campus.manage init
systemctl enable campus-dns campus-controller campus-web campus-accounting nginx
bash scripts/start.sh
echo 'Setup complete. Import /etc/campus/tls/campus-ca.crt in each client, then create accounts (INSTALLATION.md).'
