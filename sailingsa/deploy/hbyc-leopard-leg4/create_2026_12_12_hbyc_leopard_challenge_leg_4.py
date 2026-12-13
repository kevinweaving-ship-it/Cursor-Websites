#!/usr/bin/env python3
"""Insert 2026 Leopard Challenge Leg 4 (HBYC Hunter 19). Idempotent."""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg2
import psycopg2.extras

RID = "2026-12-12-hbyc-leopard-challenge-leg-4"
EVENT_NAME = "2026 Leopard Challenge Leg 4"
HOST_CLUB_ID = 8
HOST_CLUB_CODE = "HBYC"
HOST_CLUB_NAME = "Hout Bay Yacht Club"
START = date(2026, 12, 12)
END = date(2026, 12, 12)
TZ = ZoneInfo("Africa/Johannesburg")
ENTRY_SOURCE = "hbyc_leopard_leg4_2026_12"
HOST_LOGO = "/artwork/Club Logo/HBYC.png"
CLASS_LOGO = "/artwork/Class Logo/Hunter-19-Class-Logo.png"
SOURCE_EVENT_ID = "club-8-leopard-challenge-leg-4-2026-12-12"
HERO_URL = (
    "/sailing-roundup/issues/2026-12-14/media/"
    "2026-12-12-hbyc-leopard-challenge-leg-4-1st.jpg"
)
HERE = Path(__file__).resolve().parent
AS_AT = datetime(2026, 12, 12, 17, 50, tzinfo=TZ)
PARSE_FILE = "parse_2026-12-12-hbyc-leopard-challenge-leg-4.json"
CLASS_ID = 209
CLASS_NAME = "Hunter 19"
BLOCK_TAIL = "hunter-19"


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("DB_URL")
    if url:
        return url
    try:
        from load_db_url import find_db_url
        url = find_db_url()
    except Exception:
        url = ""
    if url:
        return url
    raise SystemExit("Set DB_URL or DATABASE_URL")


def _score_map(scores: dict) -> dict:
    out = {}
    for k, v in scores.items():
        s = str(v).strip()
        if s.endswith(".0"):
            out[k] = s
            continue
        try:
            out[k] = f"{float(s):.1f}"
        except ValueError:
            out[k] = s
    return out


def _load_parse_rows(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for r in data["rows"]:
        helm_id = r.get("helm_id")
        crew_id = r.get("crew_id")
        crew2_id = r.get("crew2_id")
        rows.append(
            {
                "rank": int(r["rank"]),
                "sail_number": str(r["sail"]),
                "boat_name": (r.get("boat") or "").strip(),
                "hull_colour": (r.get("hull") or "").strip() or None,
                "helm_name": (r.get("helm") or "").strip(),
                "helm_id": helm_id,
                "helm_temp_id": None,
                "crew_name": (r.get("crew") or "").strip(),
                "crew_id": crew_id,
                "crew_temp_id": None,
                "crew2_name": (r.get("crew2") or "").strip(),
                "crew2_id": crew2_id,
                "crew2_temp_id": None,
                "club": (r.get("club") or HOST_CLUB_CODE).strip(),
                "scores": _score_map(r["scores"]),
                "total": float(r["total"]),
                "nett": float(r["nett"]),
                "identity_status": "matched" if helm_id else "unmatched",
                "match_status_helm": "MATCH_CONFIRMED_EXACT" if helm_id else "unmatched",
                "match_status_crew": "MATCH_CONFIRMED_EXACT" if crew_id else (
                    "unmatched" if (r.get("crew") or "").strip() else None
                ),
            }
        )
    return rows, data


def upsert_header_json():
    paths = [
        Path("/var/www/sailingsa/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/api/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/static/data/wc_regatta_header_icons.json"),
    ]
    entry = {
        "left": CLASS_LOGO,
        "right": "/api/club-logo/HBYC",
        "show_fleet_header_logos": True,
        "fleet_logos": {BLOCK_TAIL: CLASS_LOGO},
        "fleet_logos_right": {BLOCK_TAIL: CLASS_LOGO},
    }
    updated = []
    for p in paths:
        if not p.parent.is_dir():
            continue
        data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        if not isinstance(data, dict):
            data = {}
        data[RID] = entry
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(p)
        updated.append(str(p))
    return updated


def _names_by_id(cur, ids: list) -> dict:
    text_ids = [str(i) for i in ids if i]
    if not text_ids:
        return {}
    cur.execute(
        "SELECT sa_sailing_id::text AS sa_sailing_id, full_name FROM public.sas_id_personal WHERE sa_sailing_id::text = ANY(%s)",
        (text_ids,),
    )
    return {str(r["sa_sailing_id"]): (r["full_name"] or "").strip() for r in cur.fetchall()}


def main() -> int:
    dry = "--dry-run" in sys.argv
    conn = psycopg2.connect(_db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("SELECT class_id, class_name FROM public.classes WHERE class_id=%s", (CLASS_ID,))
        klass = cur.fetchone()
        if not klass or str(klass["class_name"]).strip() != CLASS_NAME:
            raise SystemExit("Hunter 19 class_id 209 mismatch: %s" % klass)

        cur.execute("SELECT club_id, club_abbrev, club_fullname FROM public.clubs WHERE club_id=%s", (HOST_CLUB_ID,))
        club = cur.fetchone()
        if not club or str(club["club_abbrev"]).upper() != HOST_CLUB_CODE:
            raise SystemExit("HBYC club_id 8 mismatch: %s" % club)

        cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_abbrev IS NOT NULL")
        clubs = {str(r["club_abbrev"]).upper(): int(r["club_id"]) for r in cur.fetchall()}

        rows, parse = _load_parse_rows(HERE / PARSE_FILE)
        fleet = parse["fleet"]

        cur.execute(
            """
            INSERT INTO public.regattas (
              regatta_id, event_name, year, regatta_type,
              host_club_id, host_club_code, host_club_name,
              start_date, end_date, result_status, as_at_time,
              scoring_system, source_platform, origin, import_status,
              fleet_classes, wc_header_left_icon_url, wc_header_right_icon_url,
              ranking_eligible, blank_hub_news_image_url, blank_hub_news_show_hero
            ) VALUES (
              %s,%s,%s,%s,
              %s,%s,%s,
              %s,%s,%s,%s,
              %s,%s,%s,%s,
              %s,%s,%s,
              %s,%s,%s
            )
            ON CONFLICT (regatta_id) DO UPDATE SET
              event_name=EXCLUDED.event_name,
              year=EXCLUDED.year,
              regatta_type=EXCLUDED.regatta_type,
              host_club_id=EXCLUDED.host_club_id,
              host_club_code=EXCLUDED.host_club_code,
              host_club_name=EXCLUDED.host_club_name,
              start_date=EXCLUDED.start_date,
              end_date=EXCLUDED.end_date,
              result_status=EXCLUDED.result_status,
              as_at_time=EXCLUDED.as_at_time,
              scoring_system=EXCLUDED.scoring_system,
              source_platform=EXCLUDED.source_platform,
              origin=EXCLUDED.origin,
              import_status=EXCLUDED.import_status,
              fleet_classes=EXCLUDED.fleet_classes,
              wc_header_left_icon_url=EXCLUDED.wc_header_left_icon_url,
              wc_header_right_icon_url=EXCLUDED.wc_header_right_icon_url,
              ranking_eligible=EXCLUDED.ranking_eligible,
              blank_hub_news_image_url=EXCLUDED.blank_hub_news_image_url,
              updated_at=NOW()
            """,
            (
                RID, EVENT_NAME, 2026, "Club",
                HOST_CLUB_ID, HOST_CLUB_CODE, HOST_CLUB_NAME,
                START, END, "Final", AS_AT,
                "Appendix A", "club_sheet", "club", "parsed",
                CLASS_NAME, CLASS_LOGO, HOST_LOGO,
                False, HERO_URL, True,
            ),
        )

        extras = json.dumps(
            {
                "hero": HERO_URL,
                "photos": [
                    HERO_URL,
                    "/sailing-roundup/issues/2026-12-14/media/2026-12-12-hbyc-leopard-challenge-leg-4-2nd.jpg",
                    "/sailing-roundup/issues/2026-12-14/media/2026-12-12-hbyc-leopard-challenge-leg-4-3rd.jpg",
                ],
            }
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
                  event_status=%s, category=%s, entry_open=%s,
                  image_url=%s, extras=%s::jsonb, source_url=%s
                WHERE event_id=%s
                """,
                (
                    "club", "club", EVENT_NAME,
                    START, END, 2026,
                    HOST_CLUB_NAME, HOST_CLUB_ID, HOST_CLUB_CODE,
                    "unknown", "Club", False,
                    HERO_URL, extras, "https://sailingsa.co.za/regatta/" + RID,
                    int(ev["event_id"]),
                ),
            )
            event_id = int(ev["event_id"])
        else:
            cur.execute(
                """
                INSERT INTO public.events (
                  source, source_event_id, event_name, start_date, end_date, event_year,
                  venue_raw, host_club_id, host_club_name_raw, event_status, regatta_id,
                  origin, category, entry_open, image_url, extras, source_url
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s::jsonb,%s
                ) RETURNING event_id
                """,
                (
                    "club", SOURCE_EVENT_ID, EVENT_NAME, START, END, 2026,
                    HOST_CLUB_NAME, HOST_CLUB_ID, HOST_CLUB_CODE, "unknown", RID,
                    "club", "Club", False, HERO_URL, extras,
                    "https://sailingsa.co.za/regatta/" + RID,
                ),
            )
            event_id = int(cur.fetchone()["event_id"])

        cur.execute("SELECT COALESCE(MAX(temp_id), 0) AS m FROM public.temp_people")
        next_temp = int(cur.fetchone()["m"]) + 1

        def _ensure_temp(full_name: str, club_raw: str, sail: str, klass: str) -> str:
            nonlocal next_temp
            tid = next_temp
            next_temp += 1
            parts = [p for p in (full_name or "").split() if p]
            first = parts[0] if parts else full_name
            last = parts[-1] if parts else full_name
            cur.execute(
                """
                INSERT INTO public.temp_people (
                  temp_id, full_name, first_name, last_name,
                  primary_club, club_1, primary_sailno, primary_class
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (temp_id) DO NOTHING
                """,
                (tid, full_name, first, last, club_raw, club_raw, sail, klass),
            )
            return "TMP:%s" % tid

        bid = "%s:%s" % (RID, BLOCK_TAIL)
        cur.execute(
            """
            INSERT INTO public.regatta_blocks (
              block_id, regatta_id, class_original, class_canonical, fleet_label,
              class_id, races_sailed, discard_count, to_count, scoring_system,
              rating_system, block_label_raw, entries_raced, entries_closed
            ) VALUES (
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,false
            )
            ON CONFLICT (block_id) DO UPDATE SET
              class_original=EXCLUDED.class_original,
              class_canonical=EXCLUDED.class_canonical,
              fleet_label=EXCLUDED.fleet_label,
              class_id=EXCLUDED.class_id,
              races_sailed=EXCLUDED.races_sailed,
              discard_count=EXCLUDED.discard_count,
              to_count=EXCLUDED.to_count,
              scoring_system=EXCLUDED.scoring_system,
              rating_system=EXCLUDED.rating_system,
              block_label_raw=EXCLUDED.block_label_raw,
              entries_raced=EXCLUDED.entries_raced
            """,
            (
                bid, RID, CLASS_NAME, CLASS_NAME, CLASS_NAME,
                CLASS_ID, fleet["sailed"], fleet["discards"], fleet["to_count"],
                "Appendix A", None, CLASS_NAME, fleet["entries"],
            ),
        )

        ids = []
        for r in rows:
            for key in ("helm_id", "crew_id", "crew2_id"):
                if r.get(key):
                    ids.append(r[key])
        names = _names_by_id(cur, ids)
        cur.execute("DELETE FROM public.results WHERE regatta_id=%s AND block_id=%s", (RID, bid))
        for r in rows:
            if r["helm_id"] and names.get(str(r["helm_id"])):
                r["helm_name"] = names[str(r["helm_id"])]
            if r["crew_id"] and names.get(str(r["crew_id"])):
                r["crew_name"] = names[str(r["crew_id"])]
            if r["crew2_id"] and names.get(str(r["crew2_id"])):
                r["crew2_name"] = names[str(r["crew2_id"])]
            if not r["helm_id"] and not r["helm_temp_id"]:
                r["helm_temp_id"] = _ensure_temp(
                    r["helm_name"], r["club"], r["sail_number"], CLASS_NAME,
                )
            if r["crew_name"] and not r["crew_id"] and not r["crew_temp_id"]:
                r["crew_temp_id"] = _ensure_temp(
                    r["crew_name"], r["club"], r["sail_number"], CLASS_NAME,
                )
            cur.execute(
                """
                INSERT INTO public.results (
                  regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
                  class_id, sail_number, boat_name, hull_colour, club_raw, club_id,
                  helm_name, helm_sa_sailing_id, helm_temp_id,
                  crew_name, crew_sa_sailing_id, crew_temp_id,
                  crew2_name, crew2_sa_sailing_id, crew2_temp_id,
                  races_sailed, discard_count, ranks_sailed, raced,
                  race_scores, total_points_raw, nett_points_raw,
                  identity_status, match_status_helm, match_status_crew,
                  result_status, as_at_time,
                  event_name, start_date, end_date, host_club_name, entry_source
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,
                  %s,%s,%s,
                  %s,%s,%s,
                  %s,%s,%s,%s,
                  %s::jsonb,%s,%s,
                  %s,%s,%s,
                  %s,%s,
                  %s,%s,%s,%s,%s
                )
                """,
                (
                    RID, bid, r["rank"], CLASS_NAME,
                    CLASS_NAME, CLASS_NAME, CLASS_ID,
                    r["sail_number"], r["boat_name"], r["hull_colour"],
                    r["club"], clubs.get(r["club"].upper()),
                    r["helm_name"] or "", r["helm_id"], r["helm_temp_id"],
                    r["crew_name"] or "", r["crew_id"], r["crew_temp_id"],
                    r["crew2_name"] or None, r["crew2_id"], r["crew2_temp_id"],
                    fleet["sailed"], fleet["discards"], fleet["sailed"], True,
                    json.dumps(r["scores"]), r["total"], r["nett"],
                    r["identity_status"], r["match_status_helm"], r["match_status_crew"],
                    "Final", AS_AT,
                    EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
                ),
            )

        json_paths = upsert_header_json()
        if dry:
            conn.rollback()
            print("DRY RUN rolled back", RID, "rows", len(rows))
            return 0
        conn.commit()
        print("OK", RID)
        print("event_id", event_id)
        print("rows", len(rows))
        print("header_json", json_paths)
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
