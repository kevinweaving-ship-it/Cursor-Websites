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
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    import psycopg2
    import psycopg2.extras
except ImportError:  # unit tests import the matcher without DB drivers
    psycopg2 = None
    extras = None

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

# Sheet spelling / nicknames -> canonical SAS display. IDs still come from sas_id_personal.
NAME_ALIASES = {
    "jacqui low": "Jacqueline Low",
    "tim deverson": "Tim Deversen",
    "julie walton": "Julia Walton",
    "emma rocke": "Emma Dabbadie Rocke",
    "hellen haering": "Helen Haering",
    "helen haering": "Helen Haering",
    "cheryl deverson": "Cheryl Deversen",
    "cheryl deversen": "Cheryl Deversen",
}

# Sheet mashup = two sailors. Split by sas_id_personal year_of_birth (older first).
COMPOUND_CREW = {"harriben hudson"}
COMPOUND_GIVENS = {"harrison", "benjamin"}

# docs/README_SAS_ID_MATCHING.md first-name variants (matching only, never stored).
FIRST_NICKNAMES = {
    "harry": {"harrison", "harold", "harrie"},
    "harrison": {"harry"},
    "ben": {"benjamin", "benj"},
    "benjamin": {"ben", "benj"},
    "jacqui": {"jacqueline", "jackie"},
    "jacqueline": {"jacqui", "jackie"},
    "julie": {"julia"},
    "julia": {"julie"},
    "tim": {"timothy"},
    "timothy": {"tim"},
    "hellen": {"helen"},
    "helen": {"hellen"},
}

PLACEHOLDER_CREW = {"", "tbc", "tba", "?", "n/a", "none"}
AUTO_SIM = 0.90
AUTO_MARGIN = 0.06
CLUB_SIM = 0.82
PAIRING_FLOOR = 0.45


def _norm_name(name: str) -> str:
    return " ".join((name or "").strip().lower().split())


def _letters(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalpha())


def _first_last(name: str) -> tuple[str, str]:
    parts = _norm_name(name).split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


def _sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, _norm_name(a), _norm_name(b)).ratio()


def _given_ok(sheet_first: str, rec_first: str) -> bool:
    if not sheet_first or not rec_first:
        return True
    if sheet_first == rec_first:
        return True
    if rec_first in FIRST_NICKNAMES.get(sheet_first, ()):
        return True
    if sheet_first in FIRST_NICKNAMES.get(rec_first, ()):
        return True
    return _sim(sheet_first, rec_first) >= 0.8


def fuzzy_candidates(name: str, people: list[dict], club: str = "") -> list[tuple[float, dict]]:
    """Rank sas_id_personal rows. Never invents an id; people must already exist."""
    key = _norm_name(NAME_ALIASES.get(_norm_name(name), name))
    first, last = _first_last(key)
    club_k = (club or "").strip().upper()
    scored = []
    for rec in people:
        rec_key = _norm_name(rec.get("display") or "")
        rec_first, rec_last = _first_last(rec_key)
        if last and rec_last and _letters(last) != _letters(rec_last) and _sim(last, rec_last) < 0.82:
            continue
        if first and not _given_ok(first, rec_first):
            # Allow full-string fuzzy for compound surnames (Emma Rocke / Emma Dabbadie Rocke).
            if _sim(key, rec_key) < 0.55:
                continue
        ratio = max(_sim(key, rec_key), _sim(key, rec.get("display") or ""))
        clubs = {str(c).upper() for c in (rec.get("clubs") or []) if c}
        if club_k and club_k in clubs:
            ratio = min(1.0, ratio + 0.12)
        if ratio >= PAIRING_FLOOR:
            scored.append((ratio, rec))
    scored.sort(key=lambda x: (-x[0], x[1].get("id") or 0))
    return scored


def auto_sas_id(name: str, people: list[dict], club: str = "", used: set | None = None) -> int | None:
    """High-confidence unique match only (score >= 0.90, margin >= 0.06)."""
    used = used or set()
    if _norm_name(name) in COMPOUND_CREW:
        return None
    alias = NAME_ALIASES.get(_norm_name(name))
    if alias:
        exact = [p for p in people if _norm_name(p.get("display") or "") == _norm_name(alias) and p.get("id") not in used]
        if len(exact) == 1:
            return int(exact[0]["id"])
    ranked = [(s, rec) for s, rec in fuzzy_candidates(name, people, club) if rec.get("id") not in used]
    if not ranked:
        return None
    best_s, best = ranked[0]
    if best_s < AUTO_SIM:
        return None
    nxt = ranked[1][0] if len(ranked) > 1 else 0.0
    if best_s - nxt < AUTO_MARGIN:
        return None
    return int(best["id"])


def split_compound_crew(sheet_name: str, people: list[dict]) -> list[dict] | None:
    """HarriBen Hudson is Harrison and Benjamin — Roger's kids. Older YOB first."""
    key = _norm_name(sheet_name)
    if key not in COMPOUND_CREW:
        return None
    _first, last = _first_last(key)
    if not last:
        return None
    found = {}
    for rec in people:
        rec_first, rec_last = _first_last(rec.get("display") or "")
        if rec_last != last or rec_first not in COMPOUND_GIVENS:
            continue
        sid = rec.get("id")
        if sid is None:
            continue
        found[int(sid)] = rec
    kids = list(found.values())
    if len(kids) != 2:
        return None
    kids.sort(key=lambda p: (p.get("yob") if p.get("yob") is not None else 9999, int(p["id"])))
    return kids


def _expand_compound_crews(parse_rows, people):
    out = []
    for raw in parse_rows:
        row = dict(raw)
        if row.get("crew2_id") is not None:
            out.append(row)
            continue
        kids = split_compound_crew(row.get("crew") or "", people)
        if kids:
            row["sheet_crew"] = raw.get("crew")
            row["crew"] = kids[0]["display"]
            row["crew_id"] = int(kids[0]["id"])
            row["crew2"] = kids[1]["display"]
            row["crew2_id"] = int(kids[1]["id"])
        out.append(row)
    return out


def pairing_sas_id(name: str, helm_id, prior_pairs: list[dict], used: set | None = None) -> int | None:
    """Same helm SAS ID + similar crew name on a previous Sonnet (or any) result."""
    used = used or set()
    if helm_id is None:
        return None
    if _norm_name(name) in COMPOUND_CREW:
        return None
    key = _norm_name(NAME_ALIASES.get(_norm_name(name), name))
    hits = []
    for row in prior_pairs:
        if int(row.get("helm_id") or 0) != int(helm_id):
            continue
        cid = row.get("crew_id")
        if not cid or int(cid) in used:
            continue
        ratio = _sim(key, row.get("crew_name") or "")
        if ratio >= PAIRING_FLOOR:
            hits.append((ratio, int(cid)))
    if not hits:
        return None
    hits.sort(reverse=True)
    if hits[0][0] < 0.72:
        return None
    return hits[0][1]


def pick_unused(ranked: list[tuple[float, dict]], used: set, floor: float) -> int | None:
    for score, rec in ranked:
        sid = rec.get("id")
        if sid is None or int(sid) in used:
            continue
        if score >= floor:
            return int(sid)
    return None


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


def _canonical_full_name(row) -> str:
    full = (row.get("full_name") or "").strip()
    if "," in full:
        last, first = [p.strip() for p in full.split(",", 1)]
        if first and last:
            full = "%s %s" % (first, last)
    if not full:
        full = " ".join(
            p for p in ((row.get("first_name") or "").strip(), (row.get("last_name") or "").strip()) if p
        )
    return full


def _person_from_row(r) -> dict:
    sid = int(r["sa_sailing_id"])
    display = _canonical_full_name(r)
    clubs = [r.get("club_1"), r.get("club_2"), r.get("club_3")]
    yob = r.get("year_of_birth")
    try:
        yob = int(yob) if yob is not None else None
    except (TypeError, ValueError):
        yob = None
    return {
        "id": sid,
        "display": display,
        "clubs": [c for c in clubs if c],
        "nickname": (r.get("nickname") or "").strip(),
        "yob": yob,
    }


def _sas_map(cur, ids):
    want = sorted({int(i) for i in ids if i is not None})
    if not want:
        return {}
    cur.execute(
        """
        SELECT sa_sailing_id, full_name, first_name, last_name, club_1, club_2, club_3, nickname
        FROM public.sas_id_personal
        WHERE sa_sailing_id::text = ANY(%s)
        """,
        ([str(i) for i in want],),
    )
    return {int(r["sa_sailing_id"]): _canonical_full_name(r) for r in cur.fetchall()}


def _load_sas_people(cur, names: list[str]) -> list[dict]:
    tokens = []
    for n in names:
        alias = NAME_ALIASES.get(_norm_name(n), n)
        first, last = _first_last(alias)
        if last:
            tokens.append("%%%s%%" % last)
        if first and last:
            tokens.append("%%%s%%" % last)
    if not tokens:
        return []
    cur.execute(
        """
        SELECT sa_sailing_id, full_name, first_name, last_name, club_1, club_2, club_3, nickname, year_of_birth
        FROM public.sas_id_personal
        WHERE sa_sailing_id::text ~ '^[0-9]+$'
          AND (
            last_name ILIKE ANY(%s)
            OR full_name ILIKE ANY(%s)
            OR coalesce(nickname,'') ILIKE ANY(%s)
          )
        """,
        (tokens, tokens, tokens),
    )
    return [_person_from_row(r) for r in cur.fetchall()]


def _load_prior_pairs(cur, helm_ids: list[int]) -> list[dict]:
    if not helm_ids:
        return []
    cur.execute(
        """
        SELECT helm_sa_sailing_id AS helm_id, crew_sa_sailing_id AS crew_id, crew_name, sail_number
        FROM public.results
        WHERE class_canonical ILIKE 'Sonnet'
          AND helm_sa_sailing_id = ANY(%s)
          AND crew_sa_sailing_id IS NOT NULL
          AND regatta_id <> %s
        """,
        (helm_ids, RID),
    )
    return [dict(r) for r in cur.fetchall()]


def _store_helm_aliases(cur, pairs: list[tuple[str, int]]) -> int:
    cur.execute("SELECT to_regclass('public.sailor_helm_aliases')")
    if not cur.fetchone()["to_regclass"]:
        return 0
    n = 0
    for alias, sid in pairs:
        cur.execute(
            """
            INSERT INTO public.sailor_helm_aliases (helm_name_alias, sa_sailing_id)
            VALUES (%s, %s)
            ON CONFLICT (helm_name_alias) DO UPDATE SET sa_sailing_id = EXCLUDED.sa_sailing_id
            """,
            (_norm_name(alias), int(sid)),
        )
        n += 1
    return n


def _display_name(sheet_name: str, sas_id, sas_names: dict) -> str:
    if sas_id is not None and sas_names.get(int(sas_id)):
        return sas_names[int(sas_id)]
    key = _norm_name(sheet_name)
    alias = NAME_ALIASES.get(key)
    if alias:
        return alias
    return (sheet_name or "").strip()


def align_unmatched_crew_surname(crew_name: str, helm_name: str) -> str:
    """Unmatched crew uses the helm's SAS surname when the sheet spelling is a variant."""
    crew_name = (crew_name or "").strip()
    helm_name = (helm_name or "").strip()
    if not crew_name or not helm_name:
        return crew_name
    crew_parts = crew_name.split()
    helm_parts = helm_name.split()
    if len(crew_parts) < 2 or len(helm_parts) < 2:
        return crew_name
    crew_last, helm_last = crew_parts[-1], helm_parts[-1]
    if _norm_name(crew_last) == _norm_name(helm_last):
        return crew_name
    if _letters(crew_last) == _letters(helm_last) or _sim(crew_last, helm_last) >= 0.82:
        return " ".join(crew_parts[:-1] + [helm_last])
    return crew_name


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


def _prepare_rows(parse_rows, sas_names, people=None, prior_pairs=None):
    people = people or []
    prior_pairs = prior_pairs or []
    parse_rows = _expand_compound_crews(parse_rows, people)
    for rec in people:
        if rec.get("id") is not None and rec.get("display"):
            sas_names.setdefault(int(rec["id"]), rec["display"])
    out = []
    missing_ids = []
    used = set()
    for raw in parse_rows:
        for key, kind in (("helm_id", "helm"), ("crew_id", "crew"), ("crew2_id", "crew2")):
            sid = raw.get(key)
            if sid is None:
                continue
            sid = int(sid)
            if sid not in sas_names:
                missing_ids.append((kind, sid, raw.get(kind.replace("2", "")) if kind != "helm" else raw.get("helm")))
            used.add(sid)
    for raw in parse_rows:
        helm_id = int(raw["helm_id"]) if raw.get("helm_id") is not None else None
        crew_sheet = (raw.get("crew") or "").strip()
        crew2_sheet = (raw.get("crew2") or "").strip()
        club = (raw.get("club") or HOST_CLUB_CODE).strip().upper()
        crew_id = None
        crew_status = "unmatched"
        crew_name = ""
        crew2_id = None
        crew2_status = "unmatched"
        crew2_name = ""
        if not _is_placeholder(crew_sheet):
            json_crew = int(raw["crew_id"]) if raw.get("crew_id") is not None else None
            if json_crew is not None and json_crew not in sas_names:
                missing_ids.append(("crew", json_crew, raw.get("crew")))
            if json_crew is not None:
                crew_id = json_crew
                crew_status = "MATCH_CONFIRMED_EXACT"
            else:
                auto = auto_sas_id(crew_sheet, people, club, used)
                paired = pairing_sas_id(crew_sheet, helm_id, prior_pairs, used)
                picked = auto or paired
                if picked:
                    crew_id = picked
                    crew_status = "MATCH_FUZZY_TYPO" if auto else "MATCH_SAILOR_ALIAS"
                    sas_names.setdefault(
                        crew_id,
                        next((p["display"] for p in people if p["id"] == crew_id), crew_sheet),
                    )
            if crew_id is not None:
                used.add(int(crew_id))
            crew_name = _display_name(crew_sheet, crew_id, sas_names)
            if crew_id is None:
                helm_disp = _display_name(raw.get("helm") or "", helm_id, sas_names)
                crew_name = align_unmatched_crew_surname(crew_name, helm_disp)
        if not _is_placeholder(crew2_sheet):
            json_c2 = int(raw["crew2_id"]) if raw.get("crew2_id") is not None else None
            if json_c2 is not None and json_c2 not in sas_names:
                missing_ids.append(("crew2", json_c2, raw.get("crew2")))
            if json_c2 is not None:
                crew2_id = json_c2
                crew2_status = "MATCH_CONFIRMED_EXACT"
            else:
                auto = auto_sas_id(crew2_sheet, people, club, used)
                paired = pairing_sas_id(crew2_sheet, helm_id, prior_pairs, used)
                if auto or paired:
                    crew2_id = auto or paired
                    crew2_status = "MATCH_FUZZY_TYPO" if auto else "MATCH_SAILOR_ALIAS"
                    sas_names.setdefault(
                        crew2_id,
                        next((p["display"] for p in people if p["id"] == crew2_id), crew2_sheet),
                    )
            if crew2_id is not None:
                used.add(int(crew2_id))
            crew2_name = _display_name(crew2_sheet, crew2_id, sas_names)
        sail = str(raw.get("sail") if raw.get("sail") is not None else "").strip()
        out.append(
            {
                "sail_number": sail,
                "boat_name": raw.get("boat") or None,
                "club": club,
                "helm_name": _display_name(raw.get("helm") or "", helm_id, sas_names),
                "helm_id": helm_id,
                "crew_name": crew_name or "",
                "crew_id": crew_id,
                "crew2_name": crew2_name or "",
                "crew2_id": crew2_id,
                "identity_status": "matched" if helm_id else "unmatched",
                "match_status_helm": "MATCH_CONFIRMED_EXACT" if helm_id else "unmatched",
                "match_status_crew": crew_status if crew_id else "unmatched",
                "match_status_crew2": crew2_status if crew2_id else "unmatched",
                "sheet_note": raw.get("sheet_note"),
            }
        )
    if missing_ids:
        raise SystemExit("SAS IDs not in sas_id_personal: %s" % missing_ids)
    helms = [r["helm_id"] for r in out if r["helm_id"]]
    if len(helms) != len(set(helms)):
        raise SystemExit("duplicate helm SAS IDs in parse")
    sailor_ids = []
    for r in out:
        for k in ("helm_id", "crew_id", "crew2_id"):
            if r.get(k):
                sailor_ids.append(int(r[k]))
    if len(sailor_ids) != len(set(sailor_ids)):
        raise SystemExit("duplicate sailor SAS IDs in this event: %s" % sailor_ids)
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
                      crew2_name=%s, crew2_sa_sailing_id=%s, crew2_temp_id=NULL,
                      sail_number=%s, boat_name=COALESCE(boat_name, %s),
                      club_raw=%s, club_id=%s,
                      identity_status=%s, match_status_helm=%s, match_status_crew=%s,
                      result_status=%s, as_at_time=%s, entry_source=%s
                    WHERE result_id=%s
                    """,
                    (
                        row["helm_name"], row["helm_id"],
                        row["crew_name"] or None, row["crew_id"],
                        row["crew2_name"] or None, row["crew2_id"],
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
                      crew2_name=%s, crew2_sa_sailing_id=%s, crew2_temp_id=NULL,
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
                        row["crew_name"] or None, row["crew_id"],
                        row["crew2_name"] or None, row["crew2_id"],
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
              helm_name, helm_sa_sailing_id, helm_temp_id,
              crew_name, crew_sa_sailing_id, crew2_name, crew2_sa_sailing_id,
              races_sailed, discard_count, ranks_sailed, raced,
              race_scores, total_points_raw, nett_points_raw,
              identity_status, match_status_helm, match_status_crew, result_status, as_at_time,
              event_name, start_date, end_date, host_club_name, entry_source
            ) VALUES (
              %s,%s,%s,%s,%s,%s,
              %s,%s,%s,%s,%s,
              %s,%s,%s,
              %s,%s,%s,%s,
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
                row["helm_name"], row["helm_id"], None,
                row["crew_name"] or None, row["crew_id"],
                row["crew2_name"] or None, row["crew2_id"],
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
        sheet_names = []
        for r in parse_rows:
            for key in ("helm_id", "crew_id", "crew2_id"):
                if r.get(key) is not None:
                    ids.append(int(r[key]))
            sheet_names.append(r.get("helm") or "")
            sheet_names.append(r.get("crew") or "")
            sheet_names.append(r.get("crew2") or "")
            if r.get("sheet_crew"):
                sheet_names.append(r.get("sheet_crew") or "")
        sas_names = _sas_map(cur, ids)
        people = _load_sas_people(cur, sheet_names)
        prior_pairs = _load_prior_pairs(cur, [int(x) for x in ids])
        rows = _prepare_rows(parse_rows, sas_names, people=people, prior_pairs=prior_pairs)
        alias_pairs = []
        for raw, row in zip(parse_rows, rows):
            if row.get("crew_id") and raw.get("crew") and not _is_placeholder(raw.get("crew") or ""):
                if _norm_name(raw.get("crew") or "") != _norm_name(row["crew_name"]):
                    alias_pairs.append((raw["crew"], int(row["crew_id"])))
            if row.get("helm_id") and raw.get("helm"):
                if _norm_name(raw.get("helm") or "") != _norm_name(row["helm_name"]):
                    alias_pairs.append((raw["helm"], int(row["helm_id"])))
        stats = apply_entries(cur, rows, as_at, _club_ids(cur))
        unmatched_crew = [
            "%s / %s" % (r["helm_name"], r["crew_name"])
            for r in rows
            if r["crew_name"] and not r["crew_id"]
        ] + [
            "%s / crew2 %s" % (r["helm_name"], r["crew2_name"])
            for r in rows
            if r.get("crew2_name") and not r.get("crew2_id")
        ]
        sails = {}
        for r in rows:
            sails.setdefault(r["sail_number"] or "(blank)", []).append(r["helm_name"])
        dup_sails = {k: v for k, v in sails.items() if k != "(blank)" and len(v) > 1}
        json_paths = []
        alias_n = 0
        if dry:
            conn.rollback()
            print("DRY RUN rolled back")
        else:
            json_paths = upsert_header_json()
            conn.commit()
            print("OK", RID)
            try:
                alias_n = _store_helm_aliases(cur, alias_pairs)
                conn.commit()
            except Exception as exc:
                conn.rollback()
                print("alias_store_skipped", type(exc).__name__, exc)
        print("event", EVENT_NAME)
        print("as_at", as_at.isoformat())
        print("stats", json.dumps(stats))
        print("unmatched_crew", unmatched_crew)
        print("duplicate_sails", dup_sails)
        print("aliases_stored", alias_n)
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
