#!/usr/bin/env python3
"""Wake Google notify when publish tables or public page files change.

New URL (new issue folder, new sailor/event insert) → full sitemap rebuild.
Updated existing URL (live results, rewritten roundup) → light News24 notify.
"""
from __future__ import annotations

import fcntl
import json
import subprocess
import sys
from pathlib import Path

import psycopg2

ROOT = Path("/var/lib/sailingsa/gsc-daily")
CHECKPOINT = ROOT / "publication-counters.json"
WEB = Path("/var/www/sailingsa")
NOTIFY = WEB / "deploy" / "notify_google_publication.py"
FULL = WEB / "deploy" / "refresh-sitemap-cron.sh"
PY = Path("/var/www/sailingsa/api/venv/bin/python3")


def issue_names(web: Path = WEB) -> list[str]:
    return sorted(
        p.parent.name
        for p in (web / "sailing-roundup/issues").glob("????-??-??/index.html")
        if p.is_file()
    )


def issue_mtimes(web: Path = WEB, limit: int = 8) -> list[list]:
    paths = sorted((web / "sailing-roundup/issues").glob("????-??-??/index.html"))[-limit:]
    return [[p.parent.name, p.stat().st_mtime_ns] for p in paths]


def classify(prev: list, current: list) -> str:
    """Return 'full', 'light', or 'none'."""
    if prev == current:
        return "none"
    if not prev:
        return "full"
    try:
        prev_rows, prev_issues, prev_guides, prev_listings = prev[:4]
        curr_rows, curr_issues, curr_guides, curr_listings = current[:4]
    except Exception:
        return "full"
    if prev_issues != curr_issues or prev_guides != curr_guides or prev_listings != curr_listings:
        return "full"
    prev_ins = {row[0]: row[1] for row in prev_rows}
    curr_ins = {row[0]: row[1] for row in curr_rows}
    for name, count in curr_ins.items():
        if count > prev_ins.get(name, 0) and name != "results":
            return "full"
    return "light"


def snapshot(dsn: str) -> list:
    with psycopg2.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT relname, n_tup_ins,
                   CASE WHEN relname IN ('regattas','results') THEN n_tup_upd ELSE 0 END
            FROM pg_stat_user_tables
            WHERE schemaname='public'
              AND relname IN ('regattas','events','sas_id_personal','results','boats','clubs','classes')
            ORDER BY relname
            """
        )
        rows = [list(r) for r in cur.fetchall()]
    if len(rows) != 7:
        raise RuntimeError("Missing publication tables")
    listings = WEB / "marketplace/listings.json"
    stamp = listings.stat().st_mtime_ns if listings.is_file() else None
    return [
        rows,
        issue_names(),
        sorted(p.parent.name for p in (WEB / "guides").glob("*/index.html") if p.is_file()),
        stamp,
        issue_mtimes(),
    ]


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "publication-watch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        env = subprocess.check_output(
            ["systemctl", "show", "sailingsa-api", "-p", "Environment", "--value"],
            text=True,
        )
        dsn = next(item[7:] for item in env.split() if item.startswith("DB_URL="))
        current = snapshot(dsn)
        prev = json.loads(CHECKPOINT.read_text()) if CHECKPOINT.is_file() else []
        kind = classify(prev, current)
        if kind == "none":
            return 0
        py = str(PY if PY.is_file() else sys.executable)
        if kind == "full" and FULL.is_file():
            subprocess.run(["/bin/bash", str(FULL), "--sitemap-only"], check=True)
            if NOTIFY.is_file():
                subprocess.run([py, str(NOTIFY), "--auto-live"], check=False)
        elif kind == "light" and NOTIFY.is_file():
            done = subprocess.run([py, str(NOTIFY), "--auto-live"], check=False)
            if done.returncode != 0:
                return 1
        tmp = CHECKPOINT.with_suffix(".tmp")
        tmp.write_text(json.dumps(current))
        tmp.replace(CHECKPOINT)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
