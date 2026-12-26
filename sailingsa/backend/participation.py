#!/usr/bin/env python3
"""Canonical result participation (results.raced) and shared site statistics.

Source scores and codes are authoritative. Never set raced=TRUE merely because
races_sailed > 0 (that field is often a fleet/series race count). Never infer
participation from penalty points alone. Unresolved rows go to the validation
queue instead of being guessed.

RRS-aligned participation (event level):
  TRUE  — any race cell shows a finish or a start-area scoring code
          (numeric, discarded numeric, DNF, RET, OCS, DSQ, BFD, UFD, TLE,
          SCP, ZFP, DPI, NSC, DGM, RDG/RDGa/RDGb, RAF, DNE), or a timed /
          elapsed / laps result, or published points with no JSON scores.
  FALSE — every populated cell is DNC, DNS, and/or ENT (did not arrive or
          never started any race), or the row is an entries-only placeholder.
  QUEUE — empty scores without timed/points/laps evidence but a rank or
          other incomplete fields; unknown codes; contradictory records.
          The current raced flag is left unchanged.

Site-wide races_completed counts each (regatta, block, race key) once.
Per-sailor race counts stay SUM(race_scores keys) on raced rows.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

PARTICIPATION_CODES = frozenset(
    {
        "DNF",
        "RET",
        "RAF",
        "OCS",
        "DSQ",
        "BFD",
        "UFD",
        "TLE",
        "SCP",
        "ZFP",
        "DPI",
        "NSC",
        "DGM",
        "RDG",
        "RDGA",
        "RDGB",
        "DNE",
        "RDG-A",
        "RDG-B",
    }
)
NONSTART_CODES = frozenset({"DNC", "DNS"})
ENTRY_ONLY_CODES = frozenset({"ENT"})
KNOWN_CODES = PARTICIPATION_CODES | NONSTART_CODES | ENTRY_ONLY_CODES

CODE_RE = re.compile(r"\b([A-Za-z]{2,5})\b")
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
RACE_KEY_RE = re.compile(r"^R\d+$", re.I)


def _cells(scores: Any) -> List[Tuple[str, str]]:
    if scores is None:
        return []
    if isinstance(scores, str):
        raw = scores.strip()
        if not raw or raw in ("{}", "[]", "null"):
            return []
        try:
            scores = json.loads(raw)
        except Exception:
            return [("raw", raw)]
    if isinstance(scores, dict):
        return [(str(k), "" if v is None else str(v)) for k, v in scores.items()]
    if isinstance(scores, list):
        return [(f"R{i + 1}", "" if v is None else str(v)) for i, v in enumerate(scores)]
    return [("x", str(scores))]


def _normalize_code(code: str) -> str:
    c = (code or "").strip().upper()
    if c in ("RDGA", "RDG-A", "RDGA"):
        return "RDGA"
    if c in ("RDGB", "RDG-B"):
        return "RDGB"
    return c


def _cell_codes_and_numeric(value: str) -> Tuple[set, bool]:
    u = (value or "").strip().upper()
    if not u:
        return set(), False
    codes = {_normalize_code(c) for c in CODE_RE.findall(u)}
    stripped = CODE_RE.sub("", u)
    stripped = re.sub(r"[()\[\]]", "", stripped)
    has_num = bool(NUM_RE.search(stripped))
    return codes, has_num


def _cell_participated(value: str) -> Optional[bool]:
    """True / False / None (empty cell)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    codes, has_num = _cell_codes_and_numeric(text)
    if codes & PARTICIPATION_CODES:
        return True
    if codes and codes <= (NONSTART_CODES | ENTRY_ONLY_CODES):
        return False
    unknown = {c for c in codes if c not in KNOWN_CODES}
    if unknown:
        return None
    if has_num:
        # Bare numeric / discarded numeric is a finish. Do not treat a
        # high number as DNC merely because it equals entries+1.
        return True
    return None


def _nonempty_text(*vals: Any) -> bool:
    for v in vals:
        if v is None:
            continue
        s = str(v).strip()
        if s and s.lower() not in ("none", "null", "n/a", "-"):
            return True
    return False


def _positive_number(val: Any) -> bool:
    if val is None or val == "":
        return False
    try:
        return float(str(val).strip().split()[0]) > 0
    except (TypeError, ValueError):
        return False


def classify_result_participation(row: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
    """Return raced decision for one results row.

    Keys: raced (bool|None), queue (bool), reason (str), codes (sorted list).
    raced is None only when queue is True (leave the stored flag unchanged).
    """
    data = dict(row or {})
    data.update(kwargs)
    scores = data.get("race_scores")
    cells = _cells(scores)
    decisions: List[Optional[bool]] = []
    all_codes: set = set()
    unknown: set = set()
    for _key, val in cells:
        codes, _has_num = _cell_codes_and_numeric(val)
        all_codes |= codes
        unknown |= {c for c in codes if c not in KNOWN_CODES}
        decisions.append(_cell_participated(val))

    populated = [d for d in decisions if d is not None]
    if populated and any(d is True for d in populated):
        return {
            "raced": True,
            "queue": False,
            "reason": "participating_score",
            "codes": sorted(all_codes),
        }
    if populated and all(d is False for d in populated) and not unknown:
        reason = "dnc_dns_ent_only"
        if all_codes <= ENTRY_ONLY_CODES:
            reason = "entries_only_code"
        elif all_codes <= {"DNC"}:
            reason = "dnc_only"
        elif all_codes <= NONSTART_CODES:
            reason = "dns_dnc_only"
        return {
            "raced": False,
            "queue": False,
            "reason": reason,
            "codes": sorted(all_codes),
        }
    if unknown:
        return {
            "raced": None,
            "queue": True,
            "reason": "unknown_score_codes",
            "codes": sorted(all_codes),
        }

    timed = _nonempty_text(
        data.get("finish_time"),
        data.get("duration_time"),
        data.get("corrected_time"),
        data.get("delta_time"),
    )
    laps = _positive_number(data.get("laps"))
    points = _positive_number(data.get("total_points_raw")) or _positive_number(
        data.get("nett_points_raw")
    )
    rank_set = data.get("rank") is not None and str(data.get("rank")).strip() != ""
    races_sailed = data.get("races_sailed")
    try:
        races_sailed_n = int(races_sailed) if races_sailed is not None else 0
    except (TypeError, ValueError):
        races_sailed_n = 0

    if timed or laps:
        return {
            "raced": True,
            "queue": False,
            "reason": "timed_or_laps",
            "codes": sorted(all_codes),
        }
    if points and not populated:
        # Source stored totals without JSON race cells (offshore / RC / endurance).
        return {
            "raced": True,
            "queue": False,
            "reason": "points_without_race_scores",
            "codes": sorted(all_codes),
        }
    if not populated and not rank_set and not points and races_sailed_n <= 0:
        return {
            "raced": False,
            "queue": False,
            "reason": "entries_only",
            "codes": sorted(all_codes),
        }
    # Rank-only or races_sailed-only without scores: do not guess.
    return {
        "raced": None,
        "queue": True,
        "reason": "ambiguous_incomplete",
        "codes": sorted(all_codes),
    }


def raced_bool_for_insert(row: Optional[Dict[str, Any]] = None, **kwargs: Any) -> bool:
    """Value to store on INSERT. Queue/ambiguous defaults to FALSE (not published as sailed)."""
    decision = classify_result_participation(row, **kwargs)
    if decision["queue"]:
        return False
    return bool(decision["raced"])


# --- Shared statistics SQL (dashboard rings and /stats where definitions match) ---

ACTIVE_SAILORS_SQL = """
SELECT COUNT(DISTINCT sailor_id)::int AS n
FROM (
    SELECT r.helm_sa_sailing_id AS sailor_id
    FROM results r
    JOIN regattas reg ON reg.regatta_id = r.regatta_id
    WHERE r.raced IS TRUE
      AND r.helm_sa_sailing_id IS NOT NULL AND r.helm_sa_sailing_id::text <> ''
      AND (reg.end_date IS NOT NULL OR reg.start_date IS NOT NULL)
    UNION
    SELECT r.crew_sa_sailing_id
    FROM results r
    JOIN regattas reg ON reg.regatta_id = r.regatta_id
    WHERE r.raced IS TRUE
      AND r.crew_sa_sailing_id IS NOT NULL AND r.crew_sa_sailing_id::text <> ''
      AND (reg.end_date IS NOT NULL OR reg.start_date IS NOT NULL)
    UNION
    SELECT r.crew2_sa_sailing_id
    FROM results r
    JOIN regattas reg ON reg.regatta_id = r.regatta_id
    WHERE r.raced IS TRUE
      AND r.crew2_sa_sailing_id IS NOT NULL AND r.crew2_sa_sailing_id::text <> ''
      AND (reg.end_date IS NOT NULL OR reg.start_date IS NOT NULL)
    UNION
    SELECT r.crew3_sa_sailing_id
    FROM results r
    JOIN regattas reg ON reg.regatta_id = r.regatta_id
    WHERE r.raced IS TRUE
      AND r.crew3_sa_sailing_id IS NOT NULL AND r.crew3_sa_sailing_id::text <> ''
      AND (reg.end_date IS NOT NULL OR reg.start_date IS NOT NULL)
) u
"""

CLASSES_SAILED_SQL = """
SELECT COUNT(DISTINCT c.class_name)::int AS n
FROM results r
JOIN classes c ON c.class_id = r.class_id
WHERE r.raced IS TRUE
  AND c.class_name <> 'Unknown'
"""

REGATTAS_SAILED_SQL = """
SELECT COUNT(DISTINCT r.regatta_id)::int AS n
FROM regattas r
JOIN results res ON res.regatta_id = r.regatta_id
WHERE res.raced IS TRUE
"""

# Established live definition (do not silently change): one race-count per
# regatta = MAX(block races_sailed, result races_sailed, JSON race keys),
# then SUM across regattas. Counts each event's races once, not per competitor.
RACES_COMPLETED_SQL = """
SELECT COALESCE(SUM(races_at_event), 0)::int AS n
FROM (
    SELECT res.regatta_id,
           COALESCE(
               NULLIF(MAX(rb.races_sailed), 0),
               MAX(NULLIF(res.races_sailed, 0)),
               MAX(
                   CASE
                       WHEN res.race_scores IS NOT NULL AND res.race_scores::text <> ''
                       THEN (
                           SELECT COUNT(*)
                           FROM jsonb_object_keys(COALESCE(res.race_scores, '{}'::jsonb)) k
                           WHERE k ~ '^R[0-9]'
                       )
                       ELSE 0
                   END
               ),
               0
           )::int AS races_at_event
    FROM results res
    LEFT JOIN regatta_blocks rb ON rb.block_id = res.block_id
    WHERE res.raced IS TRUE
    GROUP BY res.regatta_id
) per_event
"""

TOTAL_REGATTAS_SQL = "SELECT COUNT(*)::int AS n FROM regattas"
TOTAL_SAILORS_REGISTERED_SQL = "SELECT COUNT(*)::int AS n FROM sas_id_personal"
TOTAL_CLASSES_SQL = "SELECT COUNT(*)::int AS n FROM classes"
TOTAL_CLUBS_SQL = "SELECT COUNT(*)::int AS n FROM clubs"
CALENDAR_EVENTS_SQL = "SELECT COUNT(*)::int AS n FROM events"
REGATTAS_WITHOUT_RESULTS_SQL = """
SELECT COUNT(*)::int AS n FROM regattas g
WHERE NOT EXISTS (SELECT 1 FROM results r WHERE r.regatta_id = g.regatta_id)
"""


def ensure_integrity_tables(conn) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS participation_flag_audit (
            id BIGSERIAL PRIMARY KEY,
            result_id BIGINT NOT NULL,
            regatta_id TEXT,
            old_raced BOOLEAN,
            new_raced BOOLEAN,
            reason TEXT,
            evidence JSONB,
            applied_at TIMESTAMPTZ DEFAULT NOW()
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS participation_validation_queue (
            id BIGSERIAL PRIMARY KEY,
            result_id BIGINT,
            regatta_id TEXT,
            reason TEXT NOT NULL,
            evidence JSONB,
            current_raced BOOLEAN,
            proposed_raced BOOLEAN,
            status TEXT NOT NULL DEFAULT 'OPEN',
            created_at TIMESTAMPTZ DEFAULT NOW()
        )
        """
    )
    conn.commit()
    cur.close()


def validate_results_publish(cur, regatta_id: str) -> Dict[str, Any]:
    """Nine pre-publish checks. failed=True must block publishing."""
    rid = str(regatta_id or "").strip()
    errors: List[str] = []
    warnings: List[str] = []
    if not rid:
        return {"ok": False, "failed": True, "errors": ["missing_regatta_id"], "warnings": []}

    cur.execute("SELECT COUNT(*) AS n FROM results WHERE regatta_id = %s", (rid,))
    n_res = int((cur.fetchone() or {}).get("n") or 0)
    cur.execute(
        "SELECT COUNT(*) AS n FROM results WHERE regatta_id = %s AND raced IS NULL",
        (rid,),
    )
    n_null = int((cur.fetchone() or {}).get("n") or 0)
    if n_null:
        errors.append(f"{n_null} results have raced NULL")

    cur.execute(
        """
        SELECT COUNT(*) AS n FROM participation_validation_queue
        WHERE status = 'OPEN' AND regatta_id = %s
        """,
        (rid,),
    )
    try:
        n_q = int((cur.fetchone() or {}).get("n") or 0)
    except Exception:
        n_q = 0
    if n_q:
        errors.append(f"{n_q} open participation queue rows")

    cur.execute(
        """
        SELECT COUNT(*) AS n FROM results
        WHERE regatta_id = %s AND raced IS TRUE
          AND race_scores IS NOT NULL AND race_scores <> '{}'::jsonb
        """,
        (rid,),
    )
    n_scored = int((cur.fetchone() or {}).get("n") or 0)
    cur.execute(
        "SELECT result_status FROM regattas WHERE regatta_id = %s LIMIT 1",
        (rid,),
    )
    row = cur.fetchone() or {}
    status = str(row.get("result_status") or "")

    if n_res == 0 and status in ("Final", "Provisional", "published", "Published"):
        warnings.append("complete_status_without_direct_results")

    cur.execute(
        """
        SELECT COUNT(*) AS n FROM results r
        WHERE r.regatta_id = %s AND r.raced IS TRUE
          AND COALESCE(r.races_sailed, 0) > 0
          AND (r.race_scores IS NULL OR r.race_scores = '{}'::jsonb)
          AND COALESCE(r.finish_time, '') = ''
          AND COALESCE(r.duration_time, '') = ''
          AND r.total_points_raw IS NULL
        """,
        (rid,),
    )
    n_blind = int((cur.fetchone() or {}).get("n") or 0)
    if n_blind:
        errors.append(f"{n_blind} raced rows lack scores, times and points")

    failed = bool(errors)
    return {
        "ok": not failed,
        "failed": failed,
        "errors": errors,
        "warnings": warnings,
        "result_rows": n_res,
        "scored_raced_rows": n_scored,
    }


def fleets_have_public_content(fleets: Optional[Iterable[Dict[str, Any]]]) -> bool:
    """True when a /regatta page has entries or results to show.

    Staging may insert a pending regatta row for an upcoming calendar event or a
    past source with no parsed scores. Those must not get a public empty URL.
    Parent hubs count once their merged fleets contain rows.
    """
    for fl in fleets or []:
        if not isinstance(fl, dict):
            continue
        rows = fl.get("rows") or fl.get("results") or []
        if rows:
            return True
    return False


PUBLIC_REGATTA_IDS_SQL = """
SELECT g.regatta_id
FROM regattas g
WHERE EXISTS (SELECT 1 FROM results x WHERE x.regatta_id = g.regatta_id)
   OR EXISTS (SELECT 1 FROM results x WHERE x.regatta_id LIKE g.regatta_id || '-%')
"""


def fleet_has_completed_races(rows: Iterable[Dict[str, Any]]) -> bool:
    """True when any result in the fleet actually raced (hide Entries Closed)."""
    for r in rows or []:
        if r.get("raced") is True:
            decision = classify_result_participation(r)
            if decision.get("raced") is True:
                return True
            if r.get("race_scores") and _cells(r.get("race_scores")):
                if any(_cell_participated(v) is True for _k, v in _cells(r.get("race_scores"))):
                    return True
    return False
