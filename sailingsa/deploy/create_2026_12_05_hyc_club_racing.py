#!/usr/bin/env python3
"""Pre-stage HYC Club Racing 5–6 Dec 2026 as a club-origin event (not SAS).

Parent Event URL: /regatta/2026-12-05-hyc-club-racing
  origin=club, source=club, regatta_type=Club, source_platform=club_sheet

Fleets:
  Carioca Schultz Single Handed  (class Carioca) — 6 races, 1 discard
  Optimist — 6 races, 1 discard from 5th race (race class Optimist A)
  ILCA Club Champs — 6 races, 1 discard from 5th race (PY vs ILCA 4.7 / 6 / 7)
  Sonnet / Hobie 16 / Dabchick / LT Windsurfer — 3 races, 0 discards

Idempotent. Carioca: --carioca-only. Other parsed fleets: --fleets=ilca-club-champs,optimist.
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

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from sailingsa.backend.participation import (  # noqa: E402
    apply_participation_on_insert,
    raced_decision_for_write,
)

RID = "2026-12-05-hyc-club-racing"
EVENT_NAME = "HYC Club Racing"
HOST_CLUB_ID = 10
HOST_CLUB_CODE = "HYC"
HOST_CLUB_NAME = "Hermanus Yacht Club"
START = date(2026, 12, 5)
END = date(2026, 12, 6)
TZ = ZoneInfo("Africa/Johannesburg")
ENTRY_SOURCE = "hyc_club_racing_carioca_schultz_2026_12"
EVENT_LOGO = "/artwork/Event Logo/HYC-Club-Racing.png"
HOST_LOGO = "/artwork/Club Logo/HYC.png"
ILCA_FLEET_LOGO = "/artwork/Class Logo/ILCA-Class-Logo.png"
SOURCE_EVENT_ID = "club-10-hyc-club-racing-2026-12-05"

HERE = Path(__file__).resolve().parent
PARSE_JSON = HERE / "parse_2026-12-05-hyc-club-racing-carioca.json"

# block_id tail : class_id, class_canonical, fleet_label, logo
FLEETS = [
    {
        "tail": "carioca",
        "class_id": 295,
        "class_name": "Carioca",
        "fleet_label": "Carioca Schultz Single Handed",
        "races_sailed": 6,
        "discard_count": 1,
        "to_count": 5,
        "entries_raced": 6,
        "scoring_system": "Appendix A",
        "logo": "/artwork/Class Logo/Carioca-Class-Logo.png",
        "has_results": True,
    },
    {
        "tail": "optimist",
        "class_id": 62,
        "class_name": "Optimist A",
        "fleet_label": "Optimist",
        "races_sailed": 6,
        "discard_count": 1,
        "to_count": 5,
        "entries_raced": 9,
        "scoring_system": "Appendix A",
        "logo": "/artwork/Class Logo/Optimist-Class-Logo.png",
        "has_results": True,
        "parse_file": "parse_2026-12-05-hyc-club-racing-optimist.json",
    },
    {
        "tail": "ilca-club-champs",
        "class_id": 46,
        "class_name": "Ilca 7",
        "fleet_label": "ILCA Club Champs",
        # Block class_id 46 is FK-only. Mixed 4.7/6/7 header uses generic ILCA logo.
        "races_sailed": 6,
        "discard_count": 1,
        "to_count": 5,
        "entries_raced": 10,
        "scoring_system": "Appendix A",
        "rating_system": "PY",
        "logo": ILCA_FLEET_LOGO,
        "has_results": True,
        "parse_file": "parse_2026-12-05-hyc-club-racing-ilca.json",
    },
    {
        "tail": "sonnet",
        "class_id": 10,
        "class_name": "Sonnet",
        "fleet_label": "Sonnet",
        "races_sailed": 3,
        "discard_count": 0,
        "to_count": 3,
        "entries_raced": 4,
        "scoring_system": "Appendix A",
        "logo": "/artwork/Class Logo/Sonnet-Class-Logo.png",
        "has_results": True,
        "parse_file": "parse_2026-12-05-hyc-club-racing-sonnet.json",
    },
    {
        "tail": "hobie",
        "class_id": 40,
        "class_name": "Hobie 16",
        "fleet_label": "Hobie 16",
        "races_sailed": 3,
        "discard_count": 0,
        "to_count": 3,
        "entries_raced": 4,
        "scoring_system": "Appendix A",
        "logo": "/artwork/Class Logo/Hobie-16-Class-Logo.png",
        "has_results": True,
        "parse_file": "parse_2026-12-05-hyc-club-racing-hobie.json",
    },
    {
        "tail": "lt-windsurfer",
        "class_id": 142,
        "class_name": "Windsurfer LT",
        "fleet_label": "LT Windsurfer",
        "races_sailed": 3,
        "discard_count": 0,
        "to_count": 3,
        "entries_raced": 1,
        "scoring_system": "Appendix A",
        "logo": "/artwork/Class Logo/Windsurfer-LT-Class-Logo.png",
        "has_results": True,
        "parse_file": "parse_2026-12-05-hyc-club-racing-lt-windsurfer.json",
    },
    {
        "tail": "dabchick",
        "class_id": 5,
        "class_name": "Dabchick",
        "fleet_label": "Dabchick",
        "races_sailed": 3,
        "discard_count": 0,
        "to_count": 3,
        "entries_raced": 1,
        "scoring_system": "Appendix A",
        "logo": "/artwork/Class Logo/Dabchick-Class-Logo.png",
        "has_results": True,
        "parse_file": "parse_2026-12-05-hyc-club-racing-dabchick.json",
    },
]


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("DB_URL")
    if url:
        return url
    raise SystemExit("Set DB_URL or DATABASE_URL")


def _as_at():
    return datetime.now(TZ).replace(microsecond=0)


def _parse_as_at(parse):
    raw = str((parse.get("fleet") or {}).get("as_at_time") or "").strip()
    if not raw:
        return _as_at()
    raw = raw.replace(" ", "T", 1)
    if raw.endswith("+02") and not raw.endswith("+02:00"):
        raw = raw + ":00"
    return datetime.fromisoformat(raw).astimezone(TZ).replace(microsecond=0)


def _score_map(scores: dict) -> dict:
    out = {}
    for k, v in scores.items():
        s = str(v).strip()
        if s.startswith("(") and s.endswith(")"):
            out[k] = s
            continue
        if s.endswith(" OCS") or " OCS" in s:
            num, _, code = s.partition(" ")
            if "." not in num:
                num = num + ".0"
            out[k] = f"{num} {code}".strip()
        else:
            if s.endswith(".0"):
                out[k] = s
            else:
                try:
                    n = float(s)
                    out[k] = f"{n:.1f}"
                except ValueError:
                    out[k] = s
    return out


def _load_parse_rows(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for i, r in enumerate(data["rows"], start=1):
        scores = _score_map(r["scores"])
        helm_id = r.get("helm_id")
        helm = (r.get("helm") or "").strip()
        rows.append(
            {
                "rank": int(r["rank"]),
                "sail_number": str(r["sail"]),
                "boat_name": r.get("boat"),
                "helm_name": helm,
                "helm_id": helm_id,
                "helm_temp_id": None if helm_id else f"TMP:{i}",
                "club": (r.get("club") or HOST_CLUB_CODE).strip(),
                "scores": scores,
                "total": float(r["total"]),
                "nett": float(r["nett"]),
                "class_id": r.get("class_id"),
                "class_name": r.get("class_name"),
                "handicap": r.get("handicap"),
                "identity_status": "matched" if helm_id else "unmatched",
                "match_status_helm": "MATCH_CONFIRMED_EXACT" if helm_id else "unmatched",
            }
        )
    return rows, data


def _load_carioca_rows():
    return _load_parse_rows(PARSE_JSON)


def upsert_header_json():
    """Event Logo left + per-fleet class logos. Host right is auto from HYC."""
    paths = [
        Path("/var/www/sailingsa/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/api/data/wc_regatta_header_icons.json"),
        Path("/var/www/sailingsa/static/data/wc_regatta_header_icons.json"),
    ]
    fleet_logos = {f["tail"]: f["logo"] for f in FLEETS}
    entry = {
        "left": EVENT_LOGO,
        "right": HOST_LOGO,
        "fleet_logos": fleet_logos,
        "fleet_logos_right": {f["tail"]: HOST_LOGO for f in FLEETS},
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


def update_carioca_only(cur, rows, parse, as_at) -> None:
    """Replace Carioca scores/ranks only. Do not touch other fleets."""
    carioca = next(f for f in FLEETS if f["tail"] == "carioca")
    bid = "%s:carioca" % RID
    cur.execute(
        """
        UPDATE public.regatta_blocks SET
          races_sailed=%s, discard_count=%s, to_count=%s,
          scoring_system=%s, entries_raced=%s, fleet_label=%s
        WHERE block_id=%s AND regatta_id=%s
        """,
        (
            carioca["races_sailed"], carioca["discard_count"], carioca["to_count"],
            carioca["scoring_system"], carioca["entries_raced"], carioca["fleet_label"],
            bid, RID,
        ),
    )
    if cur.rowcount != 1:
        raise SystemExit("carioca block missing: %s" % bid)
    cur.execute(
        """
        UPDATE public.regattas SET
          result_status=%s, as_at_time=%s, scoring_system=%s, updated_at=NOW()
        WHERE regatta_id=%s
        """,
        ("Provisional", as_at, "Appendix A", RID),
    )
    updated = 0
    for r in rows:
        cur.execute(
            """
            UPDATE public.results SET
              rank=%s, race_scores=%s::jsonb,
              total_points_raw=%s, nett_points_raw=%s,
              races_sailed=%s, discard_count=%s,
              result_status=%s, as_at_time=%s,
              fleet_label=%s
            WHERE regatta_id=%s AND block_id=%s AND sail_number=%s
            """,
            (
                r["rank"], json.dumps(r["scores"]),
                r["total"], r["nett"],
                carioca["races_sailed"], carioca["discard_count"],
                "Provisional", as_at,
                carioca["fleet_label"],
                RID, bid, r["sail_number"],
            ),
        )
        if cur.rowcount != 1:
            raise SystemExit("carioca row missing sail %s" % r["sail_number"])
        updated += 1
    if updated != 6:
        raise SystemExit("expected 6 carioca rows, updated %s" % updated)


def _club_ids(cur):
    cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_abbrev IS NOT NULL")
    return {str(r["club_abbrev"]).upper(): int(r["club_id"]) for r in cur.fetchall()}


def replace_named_fleets(cur, tails, as_at_default) -> None:
    """Replace results for named fleets only. Leaves Carioca and empty placeholders alone."""
    clubs = _club_ids(cur)
    for tail in tails:
        spec = next((f for f in FLEETS if f["tail"] == tail), None)
        if not spec or not spec.get("parse_file"):
            raise SystemExit("no parse for fleet %s" % tail)
        path = HERE / spec["parse_file"]
        rows, parse = _load_parse_rows(path)
        as_at = _parse_as_at(parse) if (parse.get("fleet") or {}).get("as_at_time") else as_at_default
        fleet_label = spec["fleet_label"]
        # validate_fleet_label() NULLs block.fleet_label when it equals a class name.
        # NBSP keeps "Optimist" visible on the results sheet without matching classes.class_name.
        cur.execute(
            """
            SELECT 1 FROM public.classes WHERE lower(class_name)=lower(%s)
            UNION
            SELECT 1 FROM public.class_aliases WHERE lower(alias)=lower(%s)
            LIMIT 1
            """,
            (fleet_label, fleet_label),
        )
        block_fleet_label = (fleet_label + "\u00a0") if cur.fetchone() else fleet_label
        bid = "%s:%s" % (RID, tail)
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
                    bid, RID, spec["class_name"], spec["class_name"], block_fleet_label,
                    spec["class_id"], spec["races_sailed"], spec["discard_count"], spec["to_count"],
                    spec["scoring_system"], spec.get("rating_system"), spec["fleet_label"],
                    spec["entries_raced"],
                ),
        )
        ids = [str(r["helm_id"]) for r in rows if r["helm_id"]]
        names = {}
        if ids:
            cur.execute(
                "SELECT sa_sailing_id::text AS sa_sailing_id, full_name FROM public.sas_id_personal WHERE sa_sailing_id::text = ANY(%s)",
                (ids,),
            )
            for r in cur.fetchall():
                names[str(r["sa_sailing_id"])] = (r["full_name"] or "").strip()
        for r in rows:
            if r["helm_id"] and names.get(str(r["helm_id"])):
                r["helm_name"] = names[str(r["helm_id"])]
        cur.execute("DELETE FROM public.results WHERE regatta_id=%s AND block_id=%s", (RID, bid))
        for r in rows:
            club = r.get("club") or HOST_CLUB_CODE
            class_name = r.get("class_name") or spec["class_name"]
            class_id = r.get("class_id") or spec["class_id"]
            cur.execute(
                """
                INSERT INTO public.results (
                  regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
                  class_id, sail_number, boat_name, club_raw, club_id,
                  helm_name, helm_sa_sailing_id, helm_temp_id, crew_name,
                  races_sailed, discard_count, ranks_sailed, raced,
                  race_scores, total_points_raw, nett_points_raw, handicap,
                  identity_status, match_status_helm, result_status, as_at_time,
                  event_name, start_date, end_date, host_club_name, entry_source
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s::jsonb,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,%s,%s
                )
                RETURNING result_id
                """,
                (
                    RID, bid, r["rank"], fleet_label,
                    class_name, class_name, class_id,
                    r["sail_number"], r["boat_name"],
                    club, clubs.get(club.upper()),
                    r["helm_name"] or "", r["helm_id"], r["helm_temp_id"], "",
                    spec["races_sailed"], spec["discard_count"], spec["races_sailed"],
                    raced_decision_for_write(
                        race_scores=r["scores"],
                        rank=r.get("rank"),
                        total_points_raw=r.get("total"),
                        nett_points_raw=r.get("nett"),
                    )["stored_raced"],
                    json.dumps(r["scores"]), r["total"], r["nett"], r.get("handicap"),
                    r["identity_status"], r["match_status_helm"], "Provisional", as_at,
                    EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
                ),
            )
            new_id = (cur.fetchone() or {}).get("result_id")
            if new_id:
                apply_participation_on_insert(
                    cur,
                    int(new_id),
                    RID,
                    {
                        "race_scores": r["scores"],
                        "rank": r.get("rank"),
                        "total_points_raw": r.get("total"),
                        "nett_points_raw": r.get("nett"),
                    },
                )
        print("replaced", tail, "rows", len(rows))
    cur.execute(
        """
        UPDATE public.regattas SET
          result_status=%s, as_at_time=%s, scoring_system=%s, updated_at=NOW()
        WHERE regatta_id=%s
        """,
        ("Provisional", as_at_default, "Appendix A", RID),
    )


def main() -> int:
    dry = "--dry-run" in sys.argv
    carioca_only = "--carioca-only" in sys.argv
    fleet_arg = None
    for a in sys.argv[1:]:
        if a.startswith("--fleets="):
            fleet_arg = a.split("=", 1)[1]
    rows, parse = _load_carioca_rows()
    as_at = _parse_as_at(parse) if carioca_only else _as_at()
    conn = psycopg2.connect(_db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            "SELECT class_id, class_name FROM public.classes WHERE class_id = ANY(%s)",
            (sorted({f["class_id"] for f in FLEETS} | {8, 45, 46}),),
        )
        have = {int(r["class_id"]): r["class_name"] for r in cur.fetchall()}
        missing = [f for f in FLEETS if f["class_id"] not in have]
        if missing:
            raise SystemExit("Missing classes: %s" % missing)

        cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_id=%s", (HOST_CLUB_ID,))
        club = cur.fetchone()
        if not club or str(club["club_abbrev"]).upper() != HOST_CLUB_CODE:
            raise SystemExit("HYC club_id 10 mismatch: %s" % club)

        # Canonical SAS names
        ids = [str(r["helm_id"]) for r in rows if r["helm_id"]]
        names = {}
        if ids:
            cur.execute(
                "SELECT sa_sailing_id::text AS sa_sailing_id, full_name FROM public.sas_id_personal WHERE sa_sailing_id::text = ANY(%s)",
                (ids,),
            )
            for r in cur.fetchall():
                names[str(r["sa_sailing_id"])] = (r["full_name"] or "").strip()
        for r in rows:
            if r["helm_id"] and names.get(str(r["helm_id"])):
                r["helm_name"] = names[str(r["helm_id"])]

        cur.execute("SELECT 1 FROM public.regattas WHERE regatta_id=%s", (RID,))
        exists = bool(cur.fetchone())
        if fleet_arg:
            if not exists:
                raise SystemExit("regatta missing; cannot --fleets")
            tails = [t.strip() for t in fleet_arg.split(",") if t.strip()]
            as_at = _as_at()
            replace_named_fleets(cur, tails, as_at)
            json_paths = upsert_header_json()
            if dry:
                conn.rollback()
                print("DRY RUN rolled back. Would replace fleets", tails)
                return 0
            conn.commit()
            print("OK fleets", tails, RID)
            print("header_json", json_paths)
            return 0
        if carioca_only:
            if not exists:
                raise SystemExit("regatta missing; cannot --carioca-only")
            update_carioca_only(cur, rows, parse, as_at)
            if dry:
                conn.rollback()
                print("DRY RUN rolled back. Would update carioca only", RID, "rows", len(rows))
                return 0
            conn.commit()
            print("OK carioca-only", RID)
            print("carioca_rows", len(rows))
            print("parse_checksums", parse.get("checksums"))
            return 0
        if exists:
            cur.execute(
                """
                UPDATE public.regattas SET
                  event_name=%s, year=%s, regatta_type=%s,
                  host_club_id=%s, host_club_code=%s, host_club_name=%s,
                  start_date=%s, end_date=%s,
                  result_status=%s, as_at_time=%s,
                  scoring_system=%s, source_platform=%s,
                  origin=%s, import_status=%s, fleet_classes=%s,
                  wc_header_left_icon_url=%s, wc_header_right_icon_url=%s,
                  ranking_eligible=%s, updated_at=NOW()
                WHERE regatta_id=%s
                """,
                (
                    EVENT_NAME, 2026, "Club",
                    HOST_CLUB_ID, HOST_CLUB_CODE, HOST_CLUB_NAME,
                    START, END,
                    "Provisional", as_at,
                    "Appendix A", "club_sheet",
                    "club", "parsed", "Carioca",
                    EVENT_LOGO, HOST_LOGO,
                    False, RID,
                ),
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
                (
                    RID, EVENT_NAME, 2026, "Club",
                    HOST_CLUB_ID, HOST_CLUB_CODE, HOST_CLUB_NAME,
                    START, END, "Provisional", as_at,
                    "Appendix A", "club_sheet", "club", "parsed",
                    "Carioca", EVENT_LOGO, HOST_LOGO,
                    False,
                ),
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
                    "unknown", "Club", False, int(ev["event_id"]),
                ),
            )
            event_id = int(ev["event_id"])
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
                ) RETURNING event_id
                """,
                (
                    "club", SOURCE_EVENT_ID, EVENT_NAME, START, END, 2026,
                    HOST_CLUB_NAME, HOST_CLUB_ID, HOST_CLUB_CODE, "unknown", RID,
                    "club", "Club", False,
                ),
            )
            event_id = int(cur.fetchone()["event_id"])

        for f in FLEETS:
            bid = "%s:%s" % (RID, f["tail"])
            cur.execute(
                """
                INSERT INTO public.regatta_blocks (
                  block_id, regatta_id, class_original, class_canonical, fleet_label,
                  class_id, races_sailed, discard_count, to_count, scoring_system,
                  block_label_raw, entries_raced, entries_closed
                ) VALUES (
                  %s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s,false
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
                  block_label_raw=EXCLUDED.block_label_raw,
                  entries_raced=EXCLUDED.entries_raced
                """,
                (
                    bid, RID, f["class_name"], f["class_name"], f["fleet_label"],
                    f["class_id"], f["races_sailed"], f["discard_count"], f["to_count"],
                    f["scoring_system"], f["fleet_label"], f["entries_raced"],
                ),
            )

        carioca_bid = "%s:carioca" % RID
        cur.execute("DELETE FROM public.results WHERE regatta_id=%s AND block_id=%s", (RID, carioca_bid))
        for r in rows:
            cur.execute(
                """
                INSERT INTO public.results (
                  regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
                  class_id, sail_number, boat_name, club_raw, club_id,
                  helm_name, helm_sa_sailing_id, helm_temp_id, crew_name,
                  races_sailed, discard_count, ranks_sailed, raced,
                  race_scores, total_points_raw, nett_points_raw,
                  identity_status, match_status_helm, result_status, as_at_time,
                  event_name, start_date, end_date, host_club_name, entry_source
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,%s,
                  %s::jsonb,%s,%s,
                  %s,%s,%s,%s,
                  %s,%s,%s,%s,%s
                )
                RETURNING result_id
                """,
                (
                    RID, carioca_bid, r["rank"], "Carioca Schultz Single Handed",
                    "Carioca", "Carioca", 295, r["sail_number"], r["boat_name"],
                    HOST_CLUB_CODE, HOST_CLUB_ID,
                    r["helm_name"], r["helm_id"], r["helm_temp_id"], "",
                    6, 1, 6,
                    raced_decision_for_write(
                        race_scores=r["scores"],
                        rank=r.get("rank"),
                        total_points_raw=r.get("total"),
                        nett_points_raw=r.get("nett"),
                    )["stored_raced"],
                    json.dumps(r["scores"]), r["total"], r["nett"],
                    r["identity_status"], r["match_status_helm"], "Provisional", as_at,
                    EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
                ),
            )
            got = cur.fetchone()
            new_id = got["result_id"] if isinstance(got, dict) else (got[0] if got else None)
            if new_id:
                apply_participation_on_insert(
                    cur,
                    int(new_id),
                    RID,
                    {
                        "race_scores": r["scores"],
                        "rank": r.get("rank"),
                        "total_points_raw": r.get("total"),
                        "nett_points_raw": r.get("nett"),
                    },
                )

        json_paths = upsert_header_json()
        if dry:
            conn.rollback()
            print("DRY RUN rolled back. Would insert", RID, "event_id pending, rows", len(rows))
            return 0
        conn.commit()
        print("OK", RID)
        print("event_id", event_id)
        print("origin club / source club / regatta_type Club")
        print("carioca_rows", len(rows))
        print("header_json", json_paths)
        print("parse_checksums", parse.get("checksums"))
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
