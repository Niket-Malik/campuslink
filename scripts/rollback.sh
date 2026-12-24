#!/usr/bin/env bash
# Purpose: removes the campus lab networking and restores the original host state.
# This script deletes the nftables table, traffic classes, and LAN interface configuration created by setup.
# It is responsible for restoring the VM to a clean state and removing campus services.

set -euo pipefail
[[ $EUID == 0 ]] || exit 1
read -r -p 'Remove Campus networking (disconnect student adapters first). Type ROLLBACK: ' answer
[[ $answer == ROLLBACK ]] || exit 1
bash /opt/campus/scripts/stop.sh
systemctl disable campus-network campus-dns campus-controller campus-web campus-accounting
python3 - <<'PY'
import json,subprocess
from pathlib import Path
c=json.loads(Path('/etc/campus/gateway.json').read_text())
def run(*args): subprocess.run(args,check=False)
run('nft','delete','table','inet','campus')
for dev in (c['lan'],c['wan']):run('tc','qdisc','del','dev',dev,'root')
run('ip','addr','del',c['gateway']+'/24','dev',c['lan'])
run('ip','neigh','flush','dev',c['lan'],'nud','permanent')
run('sysctl','-w','net.ipv4.ip_forward='+Path('/etc/campus/previous-forwarding').read_text().strip())
run('sysctl','-w','net.ipv6.conf.'+c['lan']+'.disable_ipv6='+Path('/etc/campus/previous-ipv6').read_text().strip())
PY
rm -f /etc/nginx/conf.d/campus.conf
nginx -t && systemctl reload nginx
echo 'Own firewall/address removed. Database, certificates and source preserved. Custom previous tc roots require manual restoration.'
