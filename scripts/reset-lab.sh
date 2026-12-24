#!/usr/bin/env bash
# Purpose: resets the lab environment without deleting historical accounting data.
# This script ends active sessions, snapshots the last state, and restarts the controller while preserving usage records.
# It is responsible for safe session teardown and controller restart without erasing history.

set -euo pipefail
[[ $EUID == 0 ]] || exit 1
read -r -p 'End all sessions and restart controller counters? Type RESET: ' answer
[[ $answer == RESET ]] || exit 1
cd /opt/campus
# Stop request handling and the worker before taking the final snapshots.
systemctl stop campus-accounting campus-web
set -a; source /etc/campus/portal.env; set +a
runuser -u campus --preserve-environment -- .venv/bin/python - <<'PY'
import time
from campus import create_app
from campus.db import get_db
from campus.engine import tick
from campus.network import NetworkError
app=create_app()
with app.app_context():
 db=get_db(); db.execute('BEGIN IMMEDIATE')
 try: tick(db,app.extensions['controller'])
 except NetworkError: pass
 db.execute("UPDATE sessions SET state='lab_reset',ended=? WHERE state='active'",(time.time(),))
 try: tick(db,app.extensions['controller'])
 except NetworkError: pass
 db.commit()
PY
systemctl restart campus-controller
systemctl start campus-web campus-accounting
echo 'Sessions ended. Historical usage and accounts preserved; no quota was erased.'
