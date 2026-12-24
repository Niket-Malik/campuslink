#!/usr/bin/env bash
# Enable boot startup for a dedicated gateway with separate student VMs and cp-wan.
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run with sudo in the gateway.' >&2; exit 1; }
python3 - <<'PY'
import json
c = json.load(open('/etc/campus/gateway.json'))
if c['wan'] != 'cp-wan' or c['lan'] == 'cp-lan':
    raise SystemExit('This helper requires cp-wan and a separate student LAN interface.')
PY
test -x /opt/campus/scripts/offline-endpoint.sh
install -m 0644 /opt/campus/deploy/campus-offline-endpoint.service /etc/systemd/system/campus-offline-endpoint.service
install -d -m 0755 /etc/systemd/system/campus-network.service.d
cat > /etc/systemd/system/campus-network.service.d/offline-endpoint.conf <<'EOF'
[Unit]
Requires=campus-offline-endpoint.service
After=campus-offline-endpoint.service
EOF
systemctl daemon-reload
systemctl enable --now campus-offline-endpoint.service
systemctl enable campus-network campus-dns campus-controller campus-web campus-accounting nginx
echo 'Boot startup enabled for the offline gateway. Run start.sh and check-network.sh to verify the current session.'
