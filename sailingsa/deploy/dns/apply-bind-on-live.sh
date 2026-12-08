#!/bin/bash
# Install/refresh authoritative DNS for sailingsa.co.za on the live box.
# Recursion is off. BIND listens only on 102.218.215.253:53.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
install -m 644 "$ROOT/named.conf.options" /etc/bind/named.conf.options
install -m 644 "$ROOT/named.conf.local" /etc/bind/named.conf.local
install -m 644 "$ROOT/db.sailingsa.co.za" /etc/bind/db.sailingsa.co.za
if [[ -f "$ROOT/opendkim-TrustedHosts" ]]; then
  install -m 644 "$ROOT/opendkim-TrustedHosts" /etc/opendkim/TrustedHosts
  systemctl reload opendkim || systemctl restart opendkim
fi
named-checkconf
named-checkzone sailingsa.co.za /etc/bind/db.sailingsa.co.za
systemctl enable --now named
systemctl restart named
dig @102.218.215.253 sailingsa.co.za TXT +short
dig @102.218.215.253 ssa2026._domainkey.sailingsa.co.za TXT +short
