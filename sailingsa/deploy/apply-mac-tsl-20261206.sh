#!/usr/bin/env bash
# Run on the Mac that has ~/.ssh/sailingsa_live_key. Does not copy api.py from git.
set -euo pipefail
KEY="${SAILINGSA_SSH_KEY:-$HOME/.ssh/sailingsa_live_key}"
HOST="root@102.218.215.253"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=no)
SCP=(scp -i "$KEY" -o StrictHostKeyChecking=no)
if [[ ! -f "$KEY" ]]; then
  echo "ERROR: SSH key not found at $KEY"
  exit 1
fi
echo "=== snapshot live docroot ==="
"${SSH[@]}" "$HOST" 'ts=$(date +%Y%m%d_%H%M%S); tar -czf /root/backup_${ts}.tar.gz /var/www/sailingsa && test -s /root/backup_${ts}.tar.gz && ls -la /root/backup_${ts}.tar.gz'
echo "=== upload crop, card script, remote apply ==="
"${SSH[@]}" "$HOST" 'mkdir -p /root/incoming'
"${SCP[@]}" \
  "$ROOT/sailingsa/deploy/pending/2026-12-06-mac-tsl-hero.jpg" \
  "$ROOT/sailingsa/frontend/js/mac-tsl-20261206-live.js" \
  "$ROOT/sailingsa/deploy/apply-mac-tsl-20261206-remote.py" \
  "$HOST:/root/incoming/"
"${SSH[@]}" "$HOST" 'mkdir -p /root/incoming && python3 /root/incoming/apply-mac-tsl-20261206-remote.py /root/incoming/2026-12-06-mac-tsl-hero.jpg'
echo "=== verify ==="
curl -fsS -o /dev/null -w "event %{http_code}\n" "https://sailingsa.co.za/regatta/2026-12-06-mac-tsl"
curl -fsS "https://sailingsa.co.za/regatta/2026-12-06-mac-tsl" | grep -o 'mac-tsl-20261206-live.js[^"]*' | head -1
curl -fsS -o /dev/null -w "hero %{http_code}\n" "https://sailingsa.co.za/sailing-roundup/issues/2026-12-07/media/2026-12-06-mac-tsl-hero.jpg"
curl -fsS "https://sailingsa.co.za/sailing-roundup/feed.json" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[0]["image"])'
curl -fsS "https://sailingsa.co.za/api/regatta/2026-12-06-mac-tsl/mm-clips" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d.get("videos") or []));
[print(v.get("kind"), v.get("play_url")) for v in d.get("videos") or []]'
