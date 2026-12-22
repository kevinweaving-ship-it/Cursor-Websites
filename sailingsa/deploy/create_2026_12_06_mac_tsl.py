#!/usr/bin/env python3
"""MAC TSL 6 Dec 2026 — lite team standings from TSL_ScoreSheet_06_Dec.

Parent Event URL: /regatta/2026-12-06-mac-tsl
Club origin. Reuses last TSL Team column / TSL logos only — not the Oct live page.

Idempotent.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg2
import psycopg2.extras

RID = "2026-12-06-mac-tsl"
EVENT_NAME = "MAC TSL"
HOST_CLUB_ID = 58
HOST_CLUB_CODE = "MAC"
HOST_CLUB_NAME = "Milnerton Aquatic Club"
START = date(2026, 12, 6)
END = date(2026, 12, 6)
TZ = ZoneInfo("Africa/Johannesburg")
ENTRY_SOURCE = "mac_tsl_scoresheet_2026_12_06"
EVENT_LOGO = "/artwork/Event Logo/TSL-Team-Sailing.png"
HOST_LOGO = "/artwork/Club Logo/MAC.png"
TSL_CLASS_ID = 148
SOURCE_EVENT_ID = "club-58-mac-tsl-2026-12-06"
HERE = Path(__file__).resolve().parent
PARSE_JSON = HERE / "parse_2026-12-06-mac-tsl.json"
CLUB_IDS = {"MAC": 58, "UCT": 67, "USYC": 116}


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("DB_URL")
    if url:
        return url
    raise SystemExit("Set DB_URL or DATABASE_URL")


def _as_at():
    return datetime.now(TZ).replace(microsecond=0)


def _parse_as_at(raw: str):
    raw = str(raw or "").strip()
    if not raw:
        return _as_at()
    raw = raw.replace(" ", "T", 1)
    if raw.endswith("+02") and not raw.endswith("+02:00"):
        raw = raw + ":00"
    return datetime.fromisoformat(raw).astimezone(TZ).replace(microsecond=0)


def _row_race_scores(boat: str, races: list) -> dict:
    out = {}
    for race in races:
        n = int(race["n"])
        key = "R%d" % n
        if boat == race.get("winner"):
            out[key] = "W"
        elif boat in (race.get("blue"), race.get("green")):
            out[key] = "L"
    return out


def _load():
    data = json.loads(PARSE_JSON.read_text(encoding="utf-8"))
    fleet = data["fleet"]
    as_at = _parse_as_at(fleet.get("as_at_time"))
    races = data.get("races") or []
    rows = []
    for r in data["rows"]:
        boat = (r.get("boat") or "").strip()
        scores = r.get("race_scores") if isinstance(r.get("race_scores"), dict) else None
        if not scores:
            scores = _row_race_scores(boat, races)
        rows.append(
            {
                "rank": int(r["rank"]),
                "ordinal": r.get("ordinal") or "",
                "boat_name": boat,
                "club": (r.get("club") or HOST_CLUB_CODE).strip(),
                "total": float(r["total"]),
                "nett": float(r["nett"]),
                "race_scores": scores,
            }
        )
    return fleet, rows, as_at, data


def upsert_header_json() -> list[str]:
    paths = [
        Path("/var/www/sailingsa/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/api/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/static/data/wc_regatta_header_icons.json"),
    ]
    entry = {
        "left": EVENT_LOGO,
        "right": HOST_LOGO,
        "fleet_logos": {"tsl": "/artwork/Class Logo/TSL-Class-Logo.png"},
        "fleet_logos_right": {"tsl": HOST_LOGO},
    }
    updated = []
    for p in paths:
        if not p.parent.is_dir():
            continue
        data = {}
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
        data[RID] = entry
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(p)
        updated.append(str(p))
    return updated


def main() -> int:
    dry = "--dry-run" in sys.argv
    fleet, rows, _parsed_as_at, parse = _load()
    as_at = _as_at()
    conn = psycopg2.connect(_db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("SELECT class_id, class_name FROM public.classes WHERE class_id=%s", (TSL_CLASS_ID,))
        klass = cur.fetchone()
        if not klass or str(klass["class_name"]).upper() != "TSL":
            raise SystemExit("TSL class_id 148 mismatch: %s" % klass)
        cur.execute(
            "SELECT club_id, club_abbrev FROM public.clubs WHERE club_id=%s",
            (HOST_CLUB_ID,),
        )
        club = cur.fetchone()
        if not club or str(club["club_abbrev"]).upper() != HOST_CLUB_CODE:
            raise SystemExit("MAC club_id 58 mismatch: %s" % club)

        cur.execute("SELECT 1 FROM public.regattas WHERE regatta_id=%s", (RID,))
        exists = bool(cur.fetchone())
        vals = (
            EVENT_NAME, 2026, "Club",
            HOST_CLUB_ID, HOST_CLUB_CODE, HOST_CLUB_NAME,
            START, END, "Provisional", as_at,
            "Team Racing", "club_sheet", "club", "parsed",
            "TSL", EVENT_LOGO, HOST_LOGO, False,
        )
        if exists:
            cur.execute(
                """
                UPDATE public.regattas SET
                  event_name=%s, year=%s, regatta_type=%s,
                  host_club_id=%s, host_club_code=%s, host_club_name=%s,
                  start_date=%s, end_date=%s, result_status=%s, as_at_time=%s,
                  scoring_system=%s, source_platform=%s, origin=%s, import_status=%s,
                  fleet_classes=%s, wc_header_left_icon_url=%s, wc_header_right_icon_url=%s,
                  ranking_eligible=%s, updated_at=NOW()
                WHERE regatta_id=%s
                """,
                vals + (RID,),
            )
        else:
            cur.execute(
                """
                INSERT INTO public.regattas (
                  regatta_id, event_name, year, regatta_type,
                  host_club_id, host_club_code, host_club_name,
                  start_date, end_date, result_status, as_at_time,
                  scoring_system, source_platform, origin, import_status,
                  fleet_classes, wc_header_left_icon_url, wc_header_right_icon_url,
                  ranking_eligible
                ) VALUES (
                  %s,%s,%s,%s,
                  %s,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,
                  %s
                )
                """,
                (RID,) + vals,
            )

        cur.execute("SELECT event_id FROM public.events WHERE regatta_id=%s", (RID,))
        ev = cur.fetchone()
        if ev:
            cur.execute(
                """
                UPDATE public.events SET
                  source=%s, origin=%s, event_name=%s,
                  start_date=%s, end_date=%s, event_year=%s,
                  venue_raw=%s, host_club_id=%s, host_club_name_raw=%s,
                  event_status=%s, category=%s, entry_open=%s
                WHERE event_id=%s
                """,
                (
                    "club", "club", EVENT_NAME,
                    START, END, 2026,
                    HOST_CLUB_NAME, HOST_CLUB_ID, HOST_CLUB_CODE,
                    "live", "Club", False, int(ev["event_id"]),
                ),
            )
        else:
            cur.execute(
                """
                INSERT INTO public.events (
                  source, source_event_id, event_name, start_date, end_date, event_year,
                  venue_raw, host_club_id, host_club_name_raw, event_status, regatta_id,
                  origin, category, entry_open
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s,%s
                )
                """,
                (
                    "club", SOURCE_EVENT_ID, EVENT_NAME, START, END, 2026,
                    HOST_CLUB_NAME, HOST_CLUB_ID, HOST_CLUB_CODE, "live", RID,
                    "club", "Club", False,
                ),
            )

        bid = "%s:%s" % (RID, fleet["tail"])
        cur.execute(
            """
            INSERT INTO public.regatta_blocks (
              block_id, regatta_id, class_original, class_canonical, class_id,
              races_sailed, discard_count, to_count, scoring_system,
              block_label_raw, entries_raced, entries_closed, race_column_labels
            ) VALUES (
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,
              %s,%s,false,%s::jsonb
            )
            ON CONFLICT (block_id) DO UPDATE SET
              class_original=EXCLUDED.class_original,
              class_canonical=EXCLUDED.class_canonical,
              class_id=EXCLUDED.class_id,
              races_sailed=EXCLUDED.races_sailed,
              discard_count=EXCLUDED.discard_count,
              to_count=EXCLUDED.to_count,
              scoring_system=EXCLUDED.scoring_system,
              block_label_raw=EXCLUDED.block_label_raw,
              entries_raced=EXCLUDED.entries_raced,
              race_column_labels=EXCLUDED.race_column_labels
            """,
            (
                bid, RID, "TSL", "TSL", TSL_CLASS_ID,
                fleet["sailed"], fleet["discards"], fleet["to_count"], "Team Racing",
                "TSL", fleet["entries"], None,
            ),
        )
        cur.execute("DELETE FROM public.results WHERE regatta_id=%s", (RID,))
        for r in rows:
            club_id = CLUB_IDS.get(r["club"].upper())
            scores = r.get("race_scores") or {}
            n_sailed = len(scores)
            cur.execute(
                """
                INSERT INTO public.results (
                  regatta_id, block_id, rank, class_original, class_canonical, class_id,
                  boat_name, club_raw, club_id, helm_name,
                  races_sailed, discard_count, ranks_sailed, raced,
                  race_scores, total_points_raw, nett_points_raw,
                  identity_status, match_status_helm, result_status, as_at_time,
                  event_name, start_date, end_date, host_club_name, entry_source,
                  rank_ordinal, manually_parsed
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s::jsonb,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s
                )
                """,
                (
                    RID, bid, r["rank"], "TSL", "TSL", TSL_CLASS_ID,
                    r["boat_name"], r["club"], club_id, "",
                    n_sailed, 0, n_sailed, True,
                    json.dumps(scores), r["total"], r["nett"],
                    "unmatched", "unmatched", "Provisional", as_at,
                    EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
                    r["ordinal"], True,
                ),
            )
        print("replaced", RID, "rows", len(rows))
        json_paths = upsert_header_json()
        if dry:
            conn.rollback()
            print("DRY RUN rolled back", RID)
            return 0
        conn.commit()
        print("OK", RID)
        print("as_at", as_at)
        print("header_json", json_paths)
        print("parse", parse.get("pass"))
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
