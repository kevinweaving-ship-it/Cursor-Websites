#!/usr/bin/env python3
"""Load the official SSSA 2027 calendar into events + Gold Event URL stubs.

Idempotent. Dated poster races plus the 4 Dec year-end function.
Does not invent unnamed short-notice races. Backup dates are on the
description only — primary date is the event date.
Upcoming landing still uses the next-4 unstarted rule (show when close).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAL = HERE / "sssa_2027_calendar.json"
HOST_LOGO = "/artwork/Club Logo/SSSA.png"


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("DB_URL")
    if url:
        return url
    raise SystemExit("Set DB_URL or DATABASE_URL")


def _load() -> dict:
    return json.loads(CAL.read_text(encoding="utf-8"))


def _source_event_id(row: dict) -> str:
    ymd = str(row["date"]).replace("-", "")
    return "sssa-%s-%s" % (ymd, row["kind"])


def _description(row: dict) -> str:
    bits = ["Official SSSA 2027 calendar. No entry fees."]
    if row.get("backup"):
        b = date.fromisoformat(row["backup"]).strftime("%-d %B %Y")
        bits.append("Backup date: %s." % b)
    if row.get("notes"):
        bits.append(str(row["notes"]).strip())
    return " ".join(bits)


def upsert(cur, spec: dict, dry: bool) -> list[str]:
    done = []
    cur.execute(
        "SELECT club_id, club_abbrev FROM public.clubs WHERE club_id=%s",
        (spec["host_club_id"],),
    )
    club = cur.fetchone()
    if not club or str(club["club_abbrev"]).upper() != spec["host_club_code"]:
        raise SystemExit("SSSA club_id mismatch: %s" % club)

    for row in spec["events"]:
        start = date.fromisoformat(row["date"])
        rid = row["regatta_id"]
        sid = _source_event_id(row)
        desc = _description(row)
        if dry:
            done.append("%s %s" % (rid, row["event_name"]))
            continue
        # Match other 0-entry upcoming shells (USSA etc.): pending, no results yet.
        # Landing All Regattas only surfaces 0-entry stubs inside today..today+10 SAST.
        cur.execute(
            """
            INSERT INTO public.regattas (
                regatta_id, event_name, year,
                host_club_id, host_club_code, host_club_name,
                start_date, end_date,
                origin, import_status, source_url,
                wc_header_right_icon_url
            ) VALUES (
                %s, %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s, %s,
                %s
            )
            ON CONFLICT (regatta_id) DO UPDATE SET
                event_name = EXCLUDED.event_name,
                year = EXCLUDED.year,
                host_club_id = EXCLUDED.host_club_id,
                host_club_code = EXCLUDED.host_club_code,
                host_club_name = EXCLUDED.host_club_name,
                start_date = EXCLUDED.start_date,
                end_date = EXCLUDED.end_date,
                source_url = EXCLUDED.source_url,
                updated_at = NOW()
            """,
            (
                rid, row["event_name"], start.year,
                spec["host_club_id"], spec["host_club_code"], spec["host_club_name"],
                start, start,
                "ops_ingest", "pending", spec["source_url"],
                HOST_LOGO,
            ),
        )
        cur.execute(
            """
            INSERT INTO public.events (
                source, source_event_id, source_url,
                event_name, start_date, end_date, event_year,
                venue_raw, host_club_id, host_club_name_raw,
                event_status, regatta_id, description, organiser, contact,
                last_seen_at, origin, result_expectation, entry_open
            ) VALUES (
                %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s, %s, %s,
                NOW(), %s, %s, %s
            )
            ON CONFLICT (source, source_event_id) DO UPDATE SET
                source_url = EXCLUDED.source_url,
                event_name = EXCLUDED.event_name,
                start_date = EXCLUDED.start_date,
                end_date = EXCLUDED.end_date,
                event_year = EXCLUDED.event_year,
                venue_raw = EXCLUDED.venue_raw,
                host_club_id = EXCLUDED.host_club_id,
                host_club_name_raw = EXCLUDED.host_club_name_raw,
                event_status = EXCLUDED.event_status,
                regatta_id = EXCLUDED.regatta_id,
                description = EXCLUDED.description,
                organiser = EXCLUDED.organiser,
                contact = EXCLUDED.contact,
                last_seen_at = NOW()
            """,
            (
                spec["source"], sid, spec["source_url"],
                row["event_name"], start, start, start.year,
                spec["venue"], spec["host_club_id"], spec["host_club_name"],
                "upcoming", rid, desc, "SSSA", spec["contact"],
                "sas_scrape", "expected", False,
            ),
        )
        done.append("%s %s" % (rid, row["event_name"]))
    return done


def main() -> int:
    dry = "--dry-run" in sys.argv
    spec = _load()
    if dry:
        for row in spec["events"]:
            print("DRY", row["regatta_id"], row["event_name"], row["date"], "backup", row.get("backup"))
        print("count", len(spec["events"]))
        return 0
    import psycopg2
    import psycopg2.extras

    conn = psycopg2.connect(_db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        done = upsert(cur, spec, dry=False)
        conn.commit()
        for line in done:
            print("upsert", line)
        print("ok", len(done))
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
