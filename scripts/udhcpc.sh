#!/bin/sh
# Purpose: configures DHCP lease updates for student lab clients.
# This script applies the IP address and default route provided by the environment when the client obtains or renews a DHCP lease.
# It is responsible for setting the lease, route, and deconfig handling for lab endpoints.

case "$1" in
 bound|renew)
  ip addr replace "$ip/24" dev "$interface"
  for gw in $router; do ip route replace default via "$gw" dev "$interface"; break; done
  ;;
 deconfig) ip -4 addr flush dev "$interface" ;;
esac
