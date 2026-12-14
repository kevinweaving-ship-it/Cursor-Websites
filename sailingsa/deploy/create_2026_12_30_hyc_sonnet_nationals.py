#!/usr/bin/env python3
"""Stage HYC Sonnet Nationals 2026 pre-event entries on the results table.

Parent Event URL: /regatta/2026-12-30-hyc-sonnet-nationals
  origin=club, host HYC, class Sonnet, result_status=Provisional (never Final).

Idempotent upsert by helm SAS ID (else helm_name + sail). Does not wipe race
scores if Day 1 scoring has started. Does not delete extra entries. Later
corrections re-run this script. Never invents SAS IDs.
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

RID = "2026-12-30-hyc-sonnet-nationals"
EVENT_NAME = "2026 Sonnet National Championship"
HOST_CLUB_ID = 10
HOST_CLUB_CODE = "HYC"
HOST_CLUB_NAME = "Hermanus Yacht Club"
START = date(2026, 12, 27)
END = date(2026, 12, 30)
TZ = ZoneInfo("Africa/Johannesburg")
ENTRY_SOURCE = "hyc_sonnet_nationals_2026_pre_event"
CLASS_ID = 10
CLASS_NAME = "Sonnet"
BLOCK_TAIL = "sonnet"
EVENT_LOGO = "/artwork/Class Logo/Sonnet-Class-Logo.png"
HOST_LOGO = "/artwork/Club Logo/HYC.png"

HERE = Path(__file__).resolve().parent
PARSE_JSON = HERE / "parse_2026-12-30-hyc-sonnet-nationals.json"

# Sheet name -> SAS display used when the JSON still has the club-list spelling.
NAME_ALIASES = {
    "jacqui low": "Jacqueline Low",
    "tim deverson": "Tim Deversen",
    "julie walton": "Julia Walton",
    "harry hudson": "Harrison Hudson",
    "harriben hudson": "Benjamin Hudson",
    "emma rocke": "Emma Dabbadie Rocke",
    "hellen haering": "Hellen Haering",
}

PLACEHOLDER_CREW = {"", "tbc", "tba", "?", "n/a", "none"}


def _db_url():
    url = (os.environ.get("DB_URL") or os.environ.get("DATABASE_URL") or "").strip()
    if url:
        return url
    return None


def _connect():
    url = _db_url()
    if url:
        return psycopg2.connect(url)
    return psycopg2.connect("dbname=sailors_master user=postgres")


def _as_at():
    return datetime.now(TZ).replace(microsecond=0)


def _norm_name(name: str) -> str:
    return " ".join((name or "").strip().lower().split())


def _is_placeholder(name: str) -> bool:
    return _norm_name(name) in PLACEHOLDER_CREW


def _club_ids(cur):
    cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_abbrev IS NOT NULL")
    return {str(r["club_abbrev"]).upper(): int(r["club_id"]) for r in cur.fetchall()}


def _load_parse():
    data = json.loads(PARSE_JSON.read_text(encoding="utf-8"))
    rows = data.get("rows") or []
    if len(rows) != 17:
        raise SystemExit("expected 17 pre-event rows, got %s" % len(rows))
    return data, rows


def _sas_map(cur, ids):
    want = sorted({int(i) for i in ids if i is not None})
    if not want:
        return {}
    cur.execute(
        """
        SELECT sa_sailing_id::int AS sa_sailing_id, full_name, first_name, last_name
        FROM public.sas_id_personal
        WHERE sa_sailing_id::text = ANY(%s)
        """,
        ([str(i) for i in want],),
    )
    out = {}
    for r in cur.fetchall():
        sid = int(r["sa_sailing_id"])
        full = (r["full_name"] or "").strip()
        if "," in full:
            last, first = [p.strip() for p in full.split(",", 1)]
            if first and last:
                full = "%s %s" % (first, last)
        if not full:
            full = " ".join(p for p in ((r["first_name"] or "").strip(), (r["last_name"] or "").strip()) if p)
        out[sid] = full
    return out


def _display_name(sheet_name: str, sas_id, sas_names: dict) -> str:
    if sas_id is not None and sas_names.get(int(sas_id)):
        return sas_names[int(sas_id)]
    key = _norm_name(sheet_name)
    alias = NAME_ALIASES.get(key)
    if alias:
        return alias
    return (sheet_name or "").strip()


def _scores_have_races(raw) -> bool:
    if not raw:
        return False
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return bool(raw.strip() and raw.strip() not in ("{}", "null"))
    if not isinstance(raw, dict):
        return False
    return any(str(v).strip() for v in raw.values())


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
        if not os.access(p.parent, os.W_OK):
            continue
        data = {}
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
        data[RID] = entry
        tmp = p.with_suffix(".json.tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(p)
        except OSError:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            continue
        updated.append(str(p))
    return updated


def _prepare_rows(parse_rows, sas_names):
    out = []
    missing_ids = []
    for raw in parse_rows:
        helm_id = raw.get("helm_id")
        crew_id = raw.get("crew_id")
        if helm_id is not None:
            helm_id = int(helm_id)
            if helm_id not in sas_names:
                missing_ids.append(("helm", helm_id, raw.get("helm")))
        if crew_id is not None:
            crew_id = int(crew_id)
            if crew_id not in sas_names:
                missing_ids.append(("crew", crew_id, raw.get("crew")))
        crew_sheet = (raw.get("crew") or "").strip()
        if _is_placeholder(crew_sheet):
            crew_id = None
            crew_name = ""
        else:
            crew_name = _display_name(crew_sheet, crew_id, sas_names)
        sail = str(raw.get("sail") if raw.get("sail") is not None else "").strip()
        club = (raw.get("club") or HOST_CLUB_CODE).strip().upper()
        out.append(
            {
                "sail_number": sail,
                "boat_name": raw.get("boat") or None,
                "club": club,
                "helm_name": _display_name(raw.get("helm") or "", helm_id, sas_names),
                "helm_id": helm_id,
                "crew_name": crew_name or "",
                "crew_id": crew_id,
                "identity_status": "matched" if helm_id else "unmatched",
                "match_status_helm": "MATCH_CONFIRMED_EXACT" if helm_id else "unmatched",
                "match_status_crew": "MATCH_CONFIRMED_EXACT" if crew_id else "unmatched",
                "sheet_note": raw.get("sheet_note"),
            }
        )
    if missing_ids:
        raise SystemExit("SAS IDs not in sas_id_personal: %s" % missing_ids)
    helms = [r["helm_id"] for r in out if r["helm_id"]]
    if len(helms) != len(set(helms)):
        raise SystemExit("duplicate helm SAS IDs in parse")
    if any(not r["helm_id"] for r in out):
        raise SystemExit("every helm must have a SAS ID for this pass")
    return out


def _find_existing(cur, row):
    if row["helm_id"]:
        cur.execute(
            """
            SELECT result_id, race_scores, rank
            FROM public.results
            WHERE regatta_id=%s AND block_id=%s AND helm_sa_sailing_id=%s
            LIMIT 1
            """,
            (RID, "%s:%s" % (RID, BLOCK_TAIL), row["helm_id"]),
        )
        found = cur.fetchone()
        if found:
            return found
    cur.execute(
        """
        SELECT result_id, race_scores, rank
        FROM public.results
        WHERE regatta_id=%s AND block_id=%s
          AND helm_sa_sailing_id IS NULL
          AND lower(helm_name)=lower(%s)
          AND coalesce(sail_number,'')=%s
        LIMIT 1
        """,
        (RID, "%s:%s" % (RID, BLOCK_TAIL), row["helm_name"], row["sail_number"]),
    )
    return cur.fetchone()


def apply_entries(cur, rows, as_at, clubs):
    bid = "%s:%s" % (RID, BLOCK_TAIL)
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
          class_id=EXCLUDED.class_id,
          scoring_system=EXCLUDED.scoring_system,
          block_label_raw=EXCLUDED.block_label_raw,
          entries_closed=false
        """,
        (
            bid, RID, CLASS_NAME, CLASS_NAME, None,
            CLASS_ID, 0, 0, 0, "Appendix A",
            CLASS_NAME, len(rows),
        ),
    )
    inserted = updated = skipped_scores = 0
    for row in rows:
        club_id = clubs.get(row["club"])
        if not club_id:
            raise SystemExit("unknown club %s" % row["club"])
        existing = _find_existing(cur, row)
        if existing:
            keep_scores = _scores_have_races(existing.get("race_scores"))
            if keep_scores:
                cur.execute(
                    """
                    UPDATE public.results SET
                      helm_name=%s, helm_sa_sailing_id=%s, helm_temp_id=NULL,
                      crew_name=%s, crew_sa_sailing_id=%s,
                      sail_number=%s, boat_name=COALESCE(boat_name, %s),
                      club_raw=%s, club_id=%s,
                      identity_status=%s, match_status_helm=%s, match_status_crew=%s,
                      result_status=%s, as_at_time=%s, entry_source=%s
                    WHERE result_id=%s
                    """,
                    (
                        row["helm_name"], row["helm_id"],
                        row["crew_name"], row["crew_id"],
                        row["sail_number"] or None, row["boat_name"],
                        row["club"], club_id,
                        row["identity_status"], row["match_status_helm"], row["match_status_crew"],
                        "Provisional", as_at, ENTRY_SOURCE,
                        existing["result_id"],
                    ),
                )
                skipped_scores += 1
            else:
                cur.execute(
                    """
                    UPDATE public.results SET
                      helm_name=%s, helm_sa_sailing_id=%s, helm_temp_id=NULL,
                      crew_name=%s, crew_sa_sailing_id=%s,
                      sail_number=%s, boat_name=%s,
                      club_raw=%s, club_id=%s,
                      class_original=%s, class_canonical=%s, class_id=%s,
                      fleet_label=NULL, raced=true,
                      races_sailed=0, discard_count=0, ranks_sailed=0,
                      race_scores=%s::jsonb, total_points_raw=NULL, nett_points_raw=NULL,
                      identity_status=%s, match_status_helm=%s, match_status_crew=%s,
                      result_status=%s, as_at_time=%s,
                      event_name=%s, start_date=%s, end_date=%s, host_club_name=%s,
                      entry_source=%s, rank=NULL
                    WHERE result_id=%s
                    """,
                    (
                        row["helm_name"], row["helm_id"],
                        row["crew_name"], row["crew_id"],
                        row["sail_number"] or None, row["boat_name"],
                        row["club"], club_id,
                        CLASS_NAME, CLASS_NAME, CLASS_ID,
                        "{}",
                        row["identity_status"], row["match_status_helm"], row["match_status_crew"],
                        "Provisional", as_at,
                        EVENT_NAME, START, END, HOST_CLUB_NAME,
                        ENTRY_SOURCE, existing["result_id"],
                    ),
                )
                updated += 1
            continue
        cur.execute(
            """
            INSERT INTO public.results (
              regatta_id, block_id, rank, fleet_label, class_original, class_canonical,
              class_id, sail_number, boat_name, club_raw, club_id,
              helm_name, helm_sa_sailing_id, helm_temp_id, crew_name, crew_sa_sailing_id,
              races_sailed, discard_count, ranks_sailed, raced,
              race_scores, total_points_raw, nett_points_raw,
              identity_status, match_status_helm, match_status_crew, result_status, as_at_time,
              event_name, start_date, end_date, host_club_name, entry_source
            ) VALUES (
              %s,%s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,
              %s::jsonb,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s
            )
            """,
            (
                RID, bid, None, None,
                CLASS_NAME, CLASS_NAME, CLASS_ID,
                row["sail_number"] or None, row["boat_name"],
                row["club"], club_id,
                row["helm_name"], row["helm_id"], None, row["crew_name"], row["crew_id"],
                0, 0, 0, True,
                "{}", None, None,
                row["identity_status"], row["match_status_helm"], row["match_status_crew"],
                "Provisional", as_at,
                EVENT_NAME, START, END, HOST_CLUB_NAME, ENTRY_SOURCE,
            ),
        )
        inserted += 1
    cur.execute("SELECT COUNT(*)::int AS n FROM public.results WHERE regatta_id=%s AND block_id=%s", (RID, bid))
    n = int(cur.fetchone()["n"])
    cur.execute(
        """
        UPDATE public.regatta_blocks SET
          entries_raced=%s,
          races_sailed=CASE WHEN races_sailed > 0 THEN races_sailed ELSE 0 END,
          discard_count=CASE WHEN races_sailed > 0 THEN discard_count ELSE 0 END,
          to_count=CASE WHEN races_sailed > 0 THEN to_count ELSE 0 END
        WHERE block_id=%s AND regatta_id=%s
        """,
        (n, bid, RID),
    )
    cur.execute(
        """
        UPDATE public.regattas SET
          result_status=%s, as_at_time=%s, scoring_system=%s, updated_at=NOW()
        WHERE regatta_id=%s
        """,
        ("Provisional", as_at, "Appendix A", RID),
    )
    return {"inserted": inserted, "updated": updated, "kept_scores": skipped_scores, "entries": n}


def main() -> int:
    dry = "--dry-run" in sys.argv
    parse, parse_rows = _load_parse()
    as_at = _as_at()
    conn = _connect()
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("SELECT class_id, class_name FROM public.classes WHERE class_id=%s", (CLASS_ID,))
        klass = cur.fetchone()
        if not klass or (klass["class_name"] or "") != CLASS_NAME:
            raise SystemExit("Sonnet class_id 10 mismatch: %s" % klass)

        cur.execute("SELECT club_id, club_abbrev FROM public.clubs WHERE club_id=%s", (HOST_CLUB_ID,))
        club = cur.fetchone()
        if not club or str(club["club_abbrev"]).upper() != HOST_CLUB_CODE:
            raise SystemExit("HYC club_id 10 mismatch: %s" % club)

        cur.execute(
            "SELECT regatta_id, event_name, start_date, end_date, host_club_id FROM public.regattas WHERE regatta_id=%s",
            (RID,),
        )
        reg = cur.fetchone()
        if not reg:
            raise SystemExit("missing regatta %s" % RID)
        if int(reg["host_club_id"] or 0) != HOST_CLUB_ID:
            raise SystemExit("host_club_id mismatch: %s" % reg["host_club_id"])

        ids = []
        for r in parse_rows:
            if r.get("helm_id") is not None:
                ids.append(int(r["helm_id"]))
            if r.get("crew_id") is not None:
                ids.append(int(r["crew_id"]))
        sas_names = _sas_map(cur, ids)
        rows = _prepare_rows(parse_rows, sas_names)
        stats = apply_entries(cur, rows, as_at, _club_ids(cur))
        unmatched_crew = [
            "%s / %s" % (r["helm_name"], r["crew_name"])
            for r in rows
            if r["crew_name"] and not r["crew_id"]
        ]
        sails = {}
        for r in rows:
            sails.setdefault(r["sail_number"] or "(blank)", []).append(r["helm_name"])
        dup_sails = {k: v for k, v in sails.items() if k != "(blank)" and len(v) > 1}
        json_paths = []
        if dry:
            conn.rollback()
            print("DRY RUN rolled back")
        else:
            json_paths = upsert_header_json()
            conn.commit()
            print("OK", RID)
        print("event", EVENT_NAME)
        print("as_at", as_at.isoformat())
        print("stats", json.dumps(stats))
        print("unmatched_crew", unmatched_crew)
        print("duplicate_sails", dup_sails)
        print("header_json", json_paths)
        print("parse_notes", len(parse.get("notes") or []))
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
