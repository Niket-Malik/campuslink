#!/usr/bin/env bash
# Add the management IP to the existing portal certificate without replacing the CA.
set -euo pipefail
[[ $EUID == 0 && $# == 1 ]] || { echo 'Usage: sudo bash add-management-cert.sh MANAGEMENT_IP' >&2; exit 1; }
management=$1
gateway=$(python3 - "$management" <<'PY'
import ipaddress, json, subprocess, sys
ip = ipaddress.IPv4Address(sys.argv[1])
if ip.is_loopback or ip.is_multicast or ip.is_unspecified:
    raise SystemExit('Invalid management address')
addresses = json.loads(subprocess.check_output(['ip', '-j', '-4', 'addr']))
if not any(a.get('local') == str(ip) for link in addresses for a in link.get('addr_info', [])):
    raise SystemExit('Management address is not assigned to this gateway')
print(ipaddress.IPv4Address(json.load(open('/etc/campus/gateway.json'))['gateway']))
PY
)
cd /etc/campus/tls
if openssl verify -CAfile campus-ca.crt -verify_ip "$management" portal.crt >/dev/null 2>&1; then
 echo 'Portal certificate already covers the management address.'
 exit 0
fi
openssl x509 -in campus-ca.crt -checkend 7776000 -noout >/dev/null || { echo 'Lab CA expires within 90 days.' >&2; exit 1; }
tmp=$(mktemp -d "$PWD/.management-cert.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
openssl req -new -key portal.key -out "$tmp/portal.csr" -subj '/CN=portal.campus.test'
printf '%s\n' "subjectAltName=DNS:portal.campus.test,IP:$gateway,IP:$management" \
 'extendedKeyUsage=serverAuth' 'keyUsage=digitalSignature,keyEncipherment' > "$tmp/extensions"
serial=$(openssl rand -hex 16)
openssl x509 -req -in "$tmp/portal.csr" -CA campus-ca.crt -CAkey campus-ca.key \
 -set_serial "0x$serial" -out "$tmp/portal.crt" -days 90 -extfile "$tmp/extensions"
openssl verify -CAfile campus-ca.crt -verify_hostname portal.campus.test "$tmp/portal.crt"
openssl verify -CAfile campus-ca.crt -verify_ip "$management" "$tmp/portal.crt"
backup="portal.crt.before-management-$(date +%Y%m%d-%H%M%S)"
cp -p portal.crt "$backup"
install -m 0644 "$tmp/portal.crt" "$tmp/installed.crt"
mv -f "$tmp/installed.crt" portal.crt
if ! nginx -t || ! systemctl reload nginx; then
 cp -p "$backup" portal.crt
 systemctl reload nginx || true
 echo 'Nginx reload failed. Original certificate restored.' >&2
 exit 1
fi
echo "Management HTTPS enabled. Previous certificate saved as $backup."
