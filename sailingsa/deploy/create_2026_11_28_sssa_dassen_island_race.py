#!/usr/bin/env python3
"""Load SSSA Dassen Island Race 28 Nov 2026 Class A/B overalls.

Parent Event URL: /regatta/2026-11-28-sssa-dassen-island-race
Existing calendar stub (event_id 259710). Prizegiving published class overalls
only — one race, no elapsed times, podium per class.

Idempotent. Does not invent the rest of the tracker fleet.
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

RID = "2026-11-28-sssa-dassen-island-race"
EVENT_NAME = "Dassen Island Race"
HOST_CLUB_ID = 168
HOST_CLUB_CODE = "SSSA"
HOST_CLUB_NAME = "Shorthanded Sailing South Africa"
START = date(2026, 11, 28)
END = date(2026, 11, 28)
TZ = ZoneInfo("Africa/Johannesburg")
ENTRY_SOURCE = "sssa_prizegiving_dassen_2026_overall"
HOST_LOGO = "/artwork/Club Logo/SSSA.png"
HERE = Path(__file__).resolve().parent
PARSE_JSON = HERE / "parse_2026-11-28-sssa-dassen-island-race.json"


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


def _load() -> tuple[list[dict], dict, datetime]:
    data = json.loads(PARSE_JSON.read_text(encoding="utf-8"))
    fleets = []
    as_at = _as_at()
    for spec in data["fleets"]:
        as_at = _parse_as_at(spec.get("as_at_time"))
        rows = []
        for r in spec["rows"]:
            helm_id = r.get("helm_id")
            rows.append(
                {
                    "rank": int(r["rank"]),
                    "ordinal": r.get("ordinal") or "",
                    "sail_number": str(r.get("sail") or ""),
                    "boat_name": (r.get("boat") or "").strip(),
                    "helm_name": (r.get("helm") or "").strip(),
                    "helm_id": helm_id,
                    "club": (r.get("club") or HOST_CLUB_CODE).strip(),
                    "class_id": r.get("class_id"),
                    "class_name": (r.get("class_name") or "").strip(),
                    "solo": bool(r.get("solo")),
                    "scores": dict(r["scores"]),
                    "total": float(r["total"]),
                    "nett": float(r["nett"]),
                    "identity_status": "matched" if helm_id else "unmatched",
                    "match_status_helm": "MATCH_CONFIRMED_EXACT" if helm_id else "unmatched",
                }
            )
        fleets.append(
            {
                "tail": spec["tail"],
                "fleet_label": spec["fleet_label"],
                "class_canonical": spec["class_canonical"],
                "races_sailed": int(spec["sailed"]),
                "discard_count": int(spec["discards"]),
                "to_count": int(spec["to_count"]),
                "entries_raced": int(spec["entries"]),
                "rows": rows,
            }
        )
    return fleets, data, as_at


def upsert_header_json() -> list[str]:
    paths = [
        Path("/var/www/sailingsa/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/api/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/static/data/wc_regatta_header_icons.json"),
    ]
    entry = {
        "left": HOST_LOGO,
        "right": HOST_LOGO,
        "fleet_logos": {},
        "fleet_logos_right": {"class-a": HOST_LOGO, "class-b": HOST_LOGO},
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
    fleets, parse, as_at = _load()
    conn = psycopg2.connect(_db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("SELECT 1 FROM public.regattas WHERE regatta_id=%s", (RID,))
        if not cur.fetchone():
            raise SystemExit("regatta missing: %s" % RID)
        cur.execute(
            "SELECT club_id, club_abbrev FROM public.clubs WHERE club_id=%s",
            (HOST_CLUB_ID,),
        )
        club = cur.fetchone()
        if not club or str(club["club_abbrev"]).upper() != HOST_CLUB_CODE:
            raise SystemExit("SSSA club_id 168 mismatch: %s" % club)

        ids = [str(r["helm_id"]) for f in fleets for r in f["rows"] if r["helm_id"]]
        names = {}
        if ids:
            cur.execute(
                """
                SELECT sa_sailing_id::text AS sa_sailing_id, full_name
                FROM public.sas_id_personal
                WHERE sa_sailing_id::text = ANY(%s)
                """,
                (ids,),
            )
            for row in cur.fetchall():
                names[str(row["sa_sailing_id"])] = (row["full_name"] or "").strip()
        for f in fleets:
            for r in f["rows"]:
                if r["helm_id"] and names.get(str(r["helm_id"])):
                    r["helm_name"] = names[str(r["helm_id"])]

        class_ids = sorted({int(r["class_id"]) for f in fleets for r in f["rows"] if r["class_id"]})
        if class_ids:
            cur.execute(
                "SELECT class_id FROM public.classes WHERE class_id = ANY(%s)",
                (class_ids,),
            )
            have = {int(x["class_id"]) for x in cur.fetchall()}
            missing = [c for c in class_ids if c not in have]
            if missing:
                raise SystemExit("Missing classes: %s" % missing)

        cur.execute(
            """
            UPDATE public.regattas SET
              event_name=%s, year=%s,
              host_club_id=%s, host_club_code=%s, host_club_name=%s,
              start_date=%s, end_date=%s,
              result_status=%s, as_at_time=%s,
              scoring_system=%s, source_platform=%s,
              origin=%s, import_status=%s,
              wc_header_right_icon_url=%s,
              ranking_eligible=%s, updated_at=NOW()
            WHERE regatta_id=%s
            """,
            (
                EVENT_NAME, 2026,
                HOST_CLUB_ID, HOST_CLUB_CODE, HOST_CLUB_NAME,
                START, END,
                "Provisional", as_at,
                "Low Point", "club_sheet",
                "club", "parsed",
                HOST_LOGO,
                False, RID,
            ),
        )
        cur.execute(
            """
            UPDATE public.events SET
              event_name=%s, start_date=%s, end_date=%s, event_year=%s,
              venue_raw=%s, host_club_id=%s, host_club_name_raw=%s,
              event_status=%s, entry_open=%s
            WHERE event_id=259710 AND regatta_id=%s
            """,
            (
                EVENT_NAME, START, END, 2026,
                "Table Bay", HOST_CLUB_ID, HOST_CLUB_NAME,
                "completed", False, RID,
            ),
        )
        if cur.rowcount != 1:
            raise SystemExit("event 259710 missing or wrong rid")

        for f in fleets:
            bid = "%s:%s" % (RID, f["tail"])
            cur.execute(
                """
                INSERT INTO public.regatta_blocks (
                  block_id, regatta_id, class_original, class_canonical, fleet_label,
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
                  fleet_label=EXCLUDED.fleet_label,
                  races_sailed=EXCLUDED.races_sailed,
                  discard_count=EXCLUDED.discard_count,
                  to_count=EXCLUDED.to_count,
                  scoring_system=EXCLUDED.scoring_system,
                  block_label_raw=EXCLUDED.block_label_raw,
                  entries_raced=EXCLUDED.entries_raced,
                  race_column_labels=EXCLUDED.race_column_labels
                """,
                (
                    bid, RID, f["class_canonical"], f["class_canonical"], f["fleet_label"],
                    f["races_sailed"], f["discard_count"], f["to_count"], "Low Point",
                    f["fleet_label"], f["entries_raced"], json.dumps(["Race 1"]),
                ),
            )
            cur.execute(
                "DELETE FROM public.results WHERE regatta_id=%s AND block_id=%s",
                (RID, bid),
            )
            for r in f["rows"]:
                crew = "solo" if r["solo"] else ""
                cur.execute(
                    """
                    INSERT INTO public.results (
                      regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
                      class_id, sail_number, boat_name, club_raw, club_id,
                      helm_name, helm_sa_sailing_id, crew_name,
                      races_sailed, discard_count, ranks_sailed, raced,
                      race_scores, total_points_raw, nett_points_raw,
                      identity_status, match_status_helm, result_status, as_at_time,
                      event_name, start_date, end_date, host_club_name, entry_source,
                      rank_ordinal, manually_parsed
                    ) VALUES (
                      %s,%s,%s,%s,%s,%s,
                      %s,%s,%s,%s,%s,
                      %s,%s,%s,
                      %s,%s,%s,%s,
                      %s::jsonb,%s,%s,
                      %s,%s,%s,%s,
                      %s,%s,%s,%s,%s,
                      %s,%s
                    )
                    """,
                    (
                        RID, bid, r["rank"], f["fleet_label"],
                        r["class_name"] or f["class_canonical"],
                        r["class_name"] or f["class_canonical"],
                        r["class_id"], r["sail_number"] or None, r["boat_name"],
                        r["club"], HOST_CLUB_ID,
                        r["helm_name"], r["helm_id"], crew,
                        f["races_sailed"], f["discard_count"], f["races_sailed"], True,
                        json.dumps(r["scores"]), r["total"], r["nett"],
                        r["identity_status"], r["match_status_helm"], "Provisional", as_at,
                        EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
                        r["ordinal"], True,
                    ),
                )
            print("replaced", f["tail"], "rows", len(f["rows"]))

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
