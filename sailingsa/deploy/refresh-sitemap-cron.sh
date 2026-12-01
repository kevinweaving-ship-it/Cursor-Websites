#!/bin/bash
# Sitemap rebuild for cron (every 15 min + after events scrape).
# Loads DB_URL from sailingsa-api systemd environment.
# Uses API venv (psycopg2). Calls utils.sitemap_builder.build_sitemap only.
# Does not recreate sitemap-priority.xml. Does not touch api.py.
set -euo pipefail
umask 022
exec 9>/run/lock/sailingsa-sitemap-publish.lock
flock 9

WEB_ROOT="${SAILINGS_WEB_ROOT:-/var/www/sailingsa}"
PY="${SAILINGS_VENV_PYTHON:-$WEB_ROOT/api/venv/bin/python3}"
INDEX_OUT="${SITEMAP_OUTPUT:-$WEB_ROOT/sitemap.xml}"

if [[ ! -x "$PY" ]]; then
  echo "[$(date -Is)] ERROR: venv python not found: $PY" >&2
  exit 1
fi

EV=$(systemctl show sailingsa-api -p Environment --value 2>/dev/null || true)
export DB_URL=$(echo "$EV" | tr ' ' '\n' | sed -n 's/^DB_URL=//p' | head -1)
if [[ -z "${DB_URL:-}" ]]; then
  echo "[$(date -Is)] ERROR: DB_URL not set (check sailingsa-api systemd Environment)" >&2
  exit 1
fi

export PYTHONPATH="$WEB_ROOT"
export SAILINGS_WEB_ROOT="$WEB_ROOT"
export SITEMAP_OUTPUT="$INDEX_OUT"
export BASE_URL="${BASE_URL:-https://sailingsa.co.za}"

echo "[$(date -Is)] sitemap refresh start → $INDEX_OUT"

# Static marketplace adverts are produced outside the main app. Keep their
# self-canonical tags correct before admitting them to the sitemap.
"$PY" "$WEB_ROOT/utils/ensure_marketplace_canonicals.py" \
  "$WEB_ROOT/marketplace/l" || {
  echo "[sitemap] marketplace canonical repair failed" >&2
  exit 1
}

"$PY" - <<'PY'
import os
import sys
import psycopg2

sys.path.insert(0, os.environ["PYTHONPATH"])

from utils.sitemap_builder import build_sitemap

out = os.environ["SITEMAP_OUTPUT"]
base = os.environ.get("BASE_URL", "https://sailingsa.co.za")

conn = psycopg2.connect(os.environ["DB_URL"])
try:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    sys.path.insert(0, os.path.join(os.environ["SAILINGS_WEB_ROOT"], "sailingsa", "backend"))
    from utils.prestage_regattas import landing_events, record_landing_intake, stage_upcoming_regattas
    today = datetime.now(ZoneInfo("Africa/Johannesburg")).date()
    hero_id, landing_ids = landing_events(conn, today)
    staged = stage_upcoming_regattas(conn, landing_event_ids=landing_ids)
    record_landing_intake(conn, hero_id, landing_ids)
    try:
        from utils.event_source_notes import refresh_event_sources
        refresh_event_sources(conn)
    except Exception as exc:
        conn.rollback()
        print(f"[race-docs] refresh failed: {exc}", flush=True)
    print(f"[event-stage] created {len(staged)} regatta shells: {', '.join(staged)}", flush=True)
    stats = build_sitemap(conn, output_path=out, base_url=base)
    if not stats or not stats.get("ok"):
        print("[sitemap] build_sitemap returned failure", file=sys.stderr)
        sys.exit(1)
    print("[sitemap] OK total_urls=%s files=%s" % (stats.get("total_urls"), stats.get("by_file")))
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT e.event_id, e.event_name, e.start_date, e.regatta_id
            FROM events e
            LEFT JOIN regattas r ON r.regatta_id = NULLIF(BTRIM(e.regatta_id), '')
            WHERE COALESCE(e.end_date, e.start_date) >= CURRENT_DATE
              AND (COALESCE(e.activity_kind, '') = 'racing'
                   OR COALESCE(e.category, '') ~* 'dinghy event|keelboat event|championship|regatta')
              AND COALESCE(e.event_status, '') !~* 'cancel|postpon'
              AND (r.regatta_id IS NULL OR r.superseded_by_regatta_id IS NOT NULL)
            ORDER BY e.start_date, e.event_id
        """)
        missing = cursor.fetchall()
    if missing:
        for event_id, title, starts, regatta_id in missing:
            print(f"[event-discovery] MISSING canonical regatta | {starts} | {event_id} | {title} | {regatta_id or '(unlinked)'}", flush=True)
    else:
        print("[event-discovery] No missing regatta links among classified races across the upcoming calendar", flush=True)

finally:
    conn.close()
PY

# Nginx serves files as www-data
chown www-data:www-data "$WEB_ROOT"/sitemap.xml "$WEB_ROOT"/sitemap-*.xml 2>/dev/null || true

# If the URL set grew (new event / sailor / weekly roundup), PUT sitemap.xml only.
if [[ -d /opt/sailingsa-gsc ]]; then
  echo "[$(date -Is)] notify Google of new sitemap URLs"
  (cd /opt/sailingsa-gsc && PYTHONPATH=/opt/sailingsa-gsc \
    "$PY" -m sailingsa.tools.gsc_daily.notify_new_urls --web-root "$WEB_ROOT") \
    || { echo "[notify] failed; retry required" >&2; exit 1; }
fi

echo "[$(date -Is)] sitemap refresh done"

# Allow manual SEO refreshes without changing landing page files.
if [[ "${1:-}" == "--sitemap-only" ]]; then
  exit 0
fi

# Pass C: Hero / Hero 2 event story cards (same cadence). Non-fatal.
if [ -f "$WEB_ROOT/sailingsa/deploy/refresh-landing-event-cards.py" ]; then
  echo "[$(date -Is)] landing event cards refresh"
  "$PY" "$WEB_ROOT/sailingsa/deploy/refresh-landing-event-cards.py" || echo "[landing-cards] failed (non-fatal)" >&2
  chown www-data:www-data "$WEB_ROOT/index.html" "$WEB_ROOT/blank.html" 2>/dev/null || true
fi
