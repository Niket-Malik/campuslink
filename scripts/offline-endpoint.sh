#!/usr/bin/env bash
# Purpose: creates a dummy WAN endpoint for offline or outage demonstrations.
# This script spins up a minimal upstream network namespace so the project can simulate a failed gateway or internet outage safely.
# It is responsible for creating a WAN namespace and running iperf3 servers for testing.

# Upstream controlled endpoint for an Internet-outage demo. Do this BEFORE setup.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
if [[ ${1:-up} == down ]]; then
 ip netns pids campus-upstream 2>/dev/null | xargs -r kill || true
 ip netns del campus-upstream 2>/dev/null || true
 ip link del cp-wan 2>/dev/null || true
 exit 0
fi
ip netns list | awk '{print $1}' | grep -qx campus-upstream && { echo 'Already created'; exit 0; }
ip netns add campus-upstream
ip link add cp-wan type veth peer name eth0 netns campus-upstream
ip addr add 192.0.2.1/24 dev cp-wan; ip link set cp-wan up
ip netns exec campus-upstream ip addr add 192.0.2.2/24 dev eth0
ip netns exec campus-upstream ip link set eth0 up
ip netns exec campus-upstream ip link set lo up
ip netns exec campus-upstream iperf3 -s -D -p 5201
ip netns exec campus-upstream iperf3 -s -D -p 5202
echo 'Configure WAN=cp-wan during setup. Test iperf3 to 192.0.2.2, never to the gateway LAN IP.'
