#!/usr/bin/env bash
# Purpose: creates the local certificate authority and portal TLS certificate.
# This script provisions the trust chain used by HTTPS login and captive portal requests in the isolated lab environment.
# It is responsible for generating the CA, issuing the portal certificate, and setting secure permissions.

set -euo pipefail
[[ $EUID == 0 ]] || exit 1
install -d -m 0700 /etc/campus/tls
cd /etc/campus/tls
if [[ ! -f campus-ca.key ]]; then
 openssl req -x509 -newkey rsa:3072 -nodes -keyout campus-ca.key -out campus-ca.crt -days 365 -subj '/CN=CampusLink Isolated Lab CA' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign'
fi
if [[ ! -f portal.crt ]]; then
 gateway=$(python3 -c 'import ipaddress,json; print(ipaddress.IPv4Address(json.load(open("/etc/campus/gateway.json"))["gateway"]))')
 openssl req -newkey rsa:2048 -nodes -keyout portal.key -out portal.csr -subj '/CN=portal.campus.test'
 printf '%s\n' "subjectAltName=DNS:portal.campus.test,IP:$gateway" 'extendedKeyUsage=serverAuth' 'keyUsage=digitalSignature,keyEncipherment' > portal.ext
 openssl x509 -req -in portal.csr -CA campus-ca.crt -CAkey campus-ca.key -CAcreateserial -out portal.crt -days 90 -extfile portal.ext
fi
chmod 0600 *.key
chmod 0644 *.crt
