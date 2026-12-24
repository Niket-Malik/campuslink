#!/usr/bin/env bash
# Purpose: builds isolated Linux namespaces for student lab clients.
# This script creates the virtual bridge and per-student network namespaces used during lab testing and validation.
# It is responsible for creating student NICs and documenting the lab topology for testing.

# Run only in the dedicated gateway VM. Native WAN remains the VirtualBox NAT adapter.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
if [[ ${1:-up} == down ]]; then
 for ns in student-a student-b; do
  ip netns pids "$ns" 2>/dev/null | xargs -r kill || true
  ip netns del "$ns" 2>/dev/null || true
 done
 ip link del cp-lan 2>/dev/null || true
 exit 0
fi
ip link show cp-lan >/dev/null 2>&1 || ip link add cp-lan type bridge
ip link set cp-lan up
for item in 'student-a 02:ca:00:00:00:01 ca' 'student-b 02:ca:00:00:00:02 cb'; do
 read -r ns mac dev <<< "$item"
 if ! ip netns list | awk '{print $1}' | grep -qx "$ns"; then
  ip netns add "$ns"
  ip link add "$dev" type veth peer name eth0 netns "$ns"
  ip link set "$dev" master cp-lan; ip link set "$dev" up
  ip netns exec "$ns" ip link set lo up
  ip netns exec "$ns" ip link set eth0 address "$mac"
  ip netns exec "$ns" ip link set eth0 up
  mkdir -p "/etc/netns/$ns"
  printf 'nameserver 10.20.30.1\n' > "/etc/netns/$ns/resolv.conf"
 fi
done
echo 'First-time installation: sudo env LAN=cp-lan WAN=enp0s3 bash scripts/setup.sh'
echo 'After gateway setup run: sudo ip netns exec student-a busybox udhcpc -n -q -i eth0 -s /opt/campus/scripts/udhcpc.sh'
echo 'Repeat for student-b. Use ip netns exec student-a curl ... for genuine independent clients.'
