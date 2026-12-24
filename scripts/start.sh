#!/usr/bin/env bash
# Purpose: starts the campus services after a controlled stop or restart.
# This script brings the network controller, web app, DNS, and accounting worker back online.
# It is responsible for starting required services and confirming the portal/controller are active.

set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Use sudo'; exit 1; }
systemctl start campus-network campus-dns campus-controller campus-web campus-accounting nginx
systemctl reload nginx
systemctl --no-pager --full status campus-controller campus-web campus-accounting
