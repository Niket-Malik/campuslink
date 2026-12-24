#!/usr/bin/env bash
# Purpose: stops campus network services in a fail-closed state.
# This script empties authorization entries, deletes traffic shapers, and stops the campus services while leaving the network blocked.
# It is responsible for cleaning up the lab without allowing unauthorized access.

set -euo pipefail
[[ $EUID == 0 ]] || exit 1
systemctl stop campus-accounting campus-web campus-controller campus-dns
# Stop lease refresh before atomically revoking grants. Keep the denying table.
if nft list table inet campus >/dev/null 2>&1; then
 printf '%s\n' 'flush set inet campus authorized' 'flush set inet campus downloads' | nft -f -
fi
python3 - <<'PY'
import json,subprocess
c=json.load(open('/etc/campus/gateway.json'))
for dev in (c['lan'],c['wan']):
 subprocess.run(['tc','qdisc','del','dev',dev,'root'],check=False)
subprocess.run(['ip','neigh','flush','dev',c['lan'],'nud','permanent'],check=False)
PY
echo 'Portal services stopped; student forwarding remains blocked. nginx and LAN stay available.'
