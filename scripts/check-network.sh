#!/usr/bin/env bash
# Purpose: validates the campus gateway and captive portal health.
# This script checks the gateway interfaces, forwarding state, and captive portal reachability before or after deployment.
# It is responsible for confirming the lab is healthy and the portal is responding.

set -euo pipefail
[[ $EUID == 0 ]] || exit 1
cd /opt/campus
python3 - <<'PY'
import json,subprocess
c=json.load(open('/etc/campus/gateway.json'))
for args in [['ip','-br','address'],['ip','route'],['nft','list','table','inet','campus']]:
 subprocess.run(args,check=True)
for dev in (c['lan'],c['wan']):
 for kind in ('class','filter'):
  subprocess.run(['tc','-s',kind,'show','dev',dev],check=True)
PY
[[ $(sysctl -n net.ipv4.ip_forward) == 1 ]] || { echo 'IPv4 forwarding is disabled.' >&2; exit 1; }
for unit in campus-network campus-controller campus-accounting campus-web campus-dns nginx; do
 systemctl is-active --quiet "$unit" || { echo "$unit is inactive. Check its systemd journal." >&2; exit 1; }
done
set -a; source /etc/campus/portal.env; set +a
.venv/bin/python - <<'PY'
import os
import sqlite3
import time
from contextlib import closing
from campus.network import Controller, NetworkError

try:
    snapshot = Controller(os.environ.get('CONTROLLER_SOCKET', '/run/campus/controller.sock')).call('snapshot')
    if not snapshot.get('available'):
        raise NetworkError('Controller did not report available accounting counters')
    with closing(sqlite3.connect(os.environ['PORTAL_DATABASE'], timeout=3)) as db:
        row = db.execute("SELECT value FROM configuration WHERE key='last_accounting'").fetchone()
    if not row or not 0 <= time.time() - float(row[0]) < 4:
        raise NetworkError('Accounting heartbeat is missing or stale')
except (NetworkError, sqlite3.Error, ValueError, KeyError) as exc:
    raise SystemExit(f'Gateway health check failed: {exc}') from None
print('Controller snapshot and recent accounting heartbeat verified.')
PY
curl --fail --max-time 5 --cacert /etc/campus/tls/campus-ca.crt --resolve portal.campus.test:443:127.0.0.1 https://portal.campus.test/api/captive
