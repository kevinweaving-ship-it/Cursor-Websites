#!/usr/bin/env python3
"""Load Windsail sid=572 live provisional scores onto 2026 Mirror Nationals.

Parent Event URL: /regatta/2026-12-13-ldyc-mirror-nationals
  result_status=Provisional - Day 1 of 3 (must not stay empty/Final)
  as_at from parse (WhatsApp race-day 13 Dec 2026 17:14 SAST after Race 3)
  One-design Mirror — H/C unused.

Idempotent. Does not rewrite origin, host, dates, or event_name.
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

RID = "2026-12-13-ldyc-mirror-nationals"
EVENT_NAME = "2026 Mirror Nationals"
HOST_CLUB_ID = 85
HOST_CLUB_CODE = "LDYC"
HOST_CLUB_NAME = "Lake Deneys Yacht Club"
START = date(2026, 12, 13)
END = date(2026, 12, 15)
TZ = ZoneInfo("Africa/Johannesburg")
ENTRY_SOURCE = "windsail_sid_572"
EVENT_LOGO = "/artwork/Class Logo/Mirror-Class-Logo.png"
HOST_LOGO = "/artwork/Club Logo/LDYC.png"
CLASS_ID = 2
CLASS_NAME = "Mirror"
FLEET_LABEL = "Mirror\u00a0"
BLOCK_TAIL = "mirror"
AS_AT_TEXT = "2026-12-13 17:14:00+02"

HERE = Path(__file__).resolve().parent
PARSE_JSON = HERE / "parse_2026-12-13-ldyc-mirror-nationals.json"

INVERTED_DISPLAY = {
    29361: "Kimberly Dube",
    29909: "Nkosikhona Linda",
    29908: "Elethu Keke",
    12878: "Max Malan",
}


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("DB_URL")
    if url:
        return url
    raise SystemExit("Set DB_URL or DATABASE_URL")


def _parse_as_at(parse):
    raw = str((parse.get("fleet") or {}).get("as_at_time") or AS_AT_TEXT).strip()
    raw = raw.replace(" ", "T", 1)
    if raw.endswith("+02") and not raw.endswith("+02:00"):
        raw = raw + ":00"
    return datetime.fromisoformat(raw).astimezone(TZ).replace(microsecond=0)


def _as_at_text(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S") + "+02"


def _score_map(scores: dict) -> dict:
    out = {}
    for k, v in scores.items():
        s = str(v).strip()
        if s.startswith("(") and s.endswith(")"):
            out[k] = s
            continue
        if " " in s:
            num, _, code = s.partition(" ")
            if "." not in num:
                try:
                    num = "%.1f" % float(num)
                except ValueError:
                    pass
            out[k] = ("%s %s" % (num, code)).strip()
            continue
        if s.endswith(".0"):
            out[k] = s
        else:
            try:
                out[k] = "%.1f" % float(s)
            except ValueError:
                out[k] = s
    return out


def _load_parse_rows(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for r in data["rows"]:
        helm_id = r.get("helm_id")
        helm = (r.get("helm") or "").strip()
        crew = (r.get("crew") or "").strip()
        crew2 = (r.get("crew2") or "").strip()
        rows.append(
            {
                "rank": int(r["rank"]),
                "sail_number": str(r["sail"]),
                "boat_name": r.get("boat"),
                "helm_name": helm,
                "helm_id": helm_id,
                "helm_temp_id": None,
                "crew_name": crew,
                "crew_id": r.get("crew_id"),
                "crew_temp_id": None,
                "crew2_name": crew2,
                "crew2_id": r.get("crew2_id"),
                "club": (r.get("club") or "").strip(),
                "scores": _score_map(r["scores"]),
                "total": float(r["total"]),
                "nett": float(r["nett"]),
                "identity_status": "matched" if helm_id else "unmatched",
                "match_status_helm": "MATCH_CONFIRMED_EXACT" if helm_id else "unmatched",
                "match_status_crew": (
                    "MATCH_CONFIRMED_EXACT" if r.get("crew_id") else ("unmatched" if crew else None)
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
        "left": EVENT_LOGO,
        "right": HOST_LOGO,
        "fleet_logos": {BLOCK_TAIL: EVENT_LOGO},
        "fleet_logos_right": {BLOCK_TAIL: HOST_LOGO},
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


def _club_ids(cur):
    cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_abbrev IS NOT NULL")
    return {str(r["club_abbrev"]).upper(): int(r["club_id"]) for r in cur.fetchall()}


def apply_rows(cur, rows, as_at) -> None:
    clubs = _club_ids(cur)
    bid = "%s:%s" % (RID, BLOCK_TAIL)
    as_at_text = _as_at_text(as_at)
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
            bid, RID, CLASS_NAME, CLASS_NAME, FLEET_LABEL,
            CLASS_ID, 3, 0, 3,
            "Appendix A", None, "Mirror",
            26,
        ),
    )
    ids = []
    for r in rows:
        for key in ("helm_id", "crew_id", "crew2_id"):
            if r.get(key):
                ids.append(str(r[key]))
    names = {}
    if ids:
        cur.execute(
            "SELECT sa_sailing_id::text AS sa_sailing_id, full_name FROM public.sas_id_personal WHERE sa_sailing_id::text = ANY(%s)",
            (ids,),
        )
        for row in cur.fetchall():
            names[str(row["sa_sailing_id"])] = (row["full_name"] or "").strip()
    for r in rows:
        hid = r.get("helm_id")
        if hid:
            display = INVERTED_DISPLAY.get(int(hid))
            canon = names.get(str(hid))
            if display:
                r["helm_name"] = display
            elif canon and "," not in canon:
                r["helm_name"] = canon
        cid = r.get("crew_id")
        if cid:
            display = INVERTED_DISPLAY.get(int(cid))
            canon = names.get(str(cid))
            if display:
                r["crew_name"] = display
            elif canon and "," not in canon:
                r["crew_name"] = canon
        c2 = r.get("crew2_id")
        if c2:
            canon = names.get(str(c2))
            if canon and "," not in canon:
                r["crew2_name"] = canon

    cur.execute("DELETE FROM public.results WHERE regatta_id=%s AND block_id=%s", (RID, bid))
    for r in rows:
        club = r.get("club") or ""
        club_id = clubs.get(club.upper()) if club else None
        cur.execute(
            """
            INSERT INTO public.results (
              regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
              class_id, sail_number, boat_name, club_raw, club_id,
              helm_name, helm_sa_sailing_id, helm_temp_id, crew_name,
              crew_sa_sailing_id, crew_temp_id, crew2_name, crew2_sa_sailing_id,
              races_sailed, discard_count, ranks_sailed, raced,
              race_scores, total_points_raw, nett_points_raw, handicap,
              identity_status, match_status_helm, match_status_crew,
              result_status, as_at_time,
              event_name, start_date, end_date, host_club_name, entry_source
            ) VALUES (
              %s,%s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,
              %s,%s,%s,%s,
              %s,%s,%s,%s,
              %s::jsonb,%s,%s,%s,
              %s,%s,%s,
              %s,%s,
              %s,%s,%s,%s,%s
            )
            """,
            (
                RID, bid, r["rank"], "Mirror",
                CLASS_NAME, CLASS_NAME, CLASS_ID,
                r["sail_number"], r["boat_name"],
                club or None, club_id,
                r["helm_name"] or "", r["helm_id"], r["helm_temp_id"], r["crew_name"] or "",
                r["crew_id"], r["crew_temp_id"], r["crew2_name"] or None, r["crew2_id"],
                3, 0, 3, True,
                json.dumps(r["scores"]), r["total"], r["nett"], None,
                r["identity_status"], r["match_status_helm"], r["match_status_crew"],
                "Provisional - Day 1 of 3", as_at_text,
                EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
            ),
        )
    cur.execute(
        """
        UPDATE public.regattas SET
          result_status=%s, as_at_time=%s, scoring_system=%s,
          source_platform=%s, import_status=%s, fleet_classes=%s,
          result_type=%s,
          wc_header_left_icon_url=%s, wc_header_right_icon_url=%s,
          updated_at=NOW()
        WHERE regatta_id=%s
        """,
        (
            "Provisional - Day 1 of 3", as_at, "Appendix A",
            "windsail", "parsed", "Mirror",
            "LOW_POINT",
            EVENT_LOGO, HOST_LOGO,
            RID,
        ),
    )
    if cur.rowcount != 1:
        raise SystemExit("regatta row missing: %s" % RID)


def main() -> int:
    dry = "--dry-run" in sys.argv
    rows, parse = _load_parse_rows(PARSE_JSON)
    if len(rows) != 26:
        raise SystemExit("expected 26 rows, got %s" % len(rows))
    netts = (parse.get("checksums") or {}).get("netts") or {}
    for r in rows:
        expected = netts.get(r["sail_number"])
        if expected is None:
            raise SystemExit("missing checksum for sail %s" % r["sail_number"])
        if abs(float(expected) - r["nett"]) > 0.01:
            raise SystemExit("nett mismatch sail %s" % r["sail_number"])
    as_at = _parse_as_at(parse)
    conn = psycopg2.connect(_db_url())
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("SELECT class_id, class_name FROM public.classes WHERE class_id=%s", (CLASS_ID,))
        cls = cur.fetchone()
        if not cls or str(cls["class_name"]).strip().lower() != "mirror":
            raise SystemExit("Mirror class_id 2 mismatch: %s" % cls)
        cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_id=%s", (HOST_CLUB_ID,))
        club = cur.fetchone()
        if not club or str(club["club_abbrev"]).upper() != HOST_CLUB_CODE:
            raise SystemExit("LDYC club_id 85 mismatch: %s" % club)
        cur.execute("SELECT 1 FROM public.regattas WHERE regatta_id=%s", (RID,))
        if not cur.fetchone():
            raise SystemExit("regatta missing: %s" % RID)
        apply_rows(cur, rows, as_at)
        json_paths = upsert_header_json()
        if dry:
            conn.rollback()
            print("DRY RUN rolled back. Would load", RID, "rows", len(rows), "as_at", _as_at_text(as_at))
            print("header_json", json_paths)
            return 0
        conn.commit()
        print("OK", RID)
        print("rows", len(rows))
        print("result_status Provisional - Day 1 of 3")
        print("as_at", _as_at_text(as_at))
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
