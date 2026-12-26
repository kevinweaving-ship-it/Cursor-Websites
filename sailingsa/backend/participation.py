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


PUBLISH_CHECK_NAMES = (
    "source_document_checksum",
    "event_identity_duplicate",
    "sas_id_canonical_name",
    "race_score_format",
    "individual_participation",
    "race_and_discard_counts",
    "ranking_scoring_checksum",
    "regatta_status",
    "db_public_reconciliation",
)


def raced_decision_for_write(row: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
    """Classifier result plus the boolean stored on INSERT.

    Unresolved rows are stored raced=FALSE and must be written to
    participation_validation_queue via apply_participation_on_insert.
    They are not published as sailed.
    """
    decision = classify_result_participation(row, **kwargs)
    stored = False if decision["queue"] else bool(decision["raced"])
    out = dict(decision)
    out["stored_raced"] = stored
    return out


def raced_bool_for_insert(row: Optional[Dict[str, Any]] = None, **kwargs: Any) -> bool:
    """Stored raced boolean for INSERT. Unresolved is FALSE — also enqueue via apply_participation_on_insert."""
    return raced_decision_for_write(row, **kwargs)["stored_raced"]


def record_participation_decision(
    cur,
    result_id: Optional[int],
    regatta_id: str,
    decision: Dict[str, Any],
    row: Optional[Dict[str, Any]] = None,
) -> None:
    """Insert an OPEN queue row for unresolved decisions. No-op when not queued."""
    if not decision.get("queue"):
        return
    ensure_integrity_tables(cur=cur)
    evidence = {
        "reason": decision.get("reason"),
        "codes": decision.get("codes") or [],
        "races_sailed": (row or {}).get("races_sailed"),
        "rank": (row or {}).get("rank"),
    }
    cur.execute(
        """
        INSERT INTO participation_validation_queue
          (result_id, regatta_id, reason, evidence, current_raced, proposed_raced, status)
        VALUES (%s, %s, %s, %s::jsonb, %s, NULL, 'OPEN')
        """,
        (
            result_id,
            str(regatta_id or "").strip() or None,
            str(decision.get("reason") or "ambiguous_incomplete"),
            json.dumps(evidence, default=str),
            (row or {}).get("raced"),
        ),
    )


def apply_participation_on_insert(
    cur,
    result_id: int,
    regatta_id: str,
    row: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    """Required immediately after every INSERT INTO results.

    Sets raced from the classifier and writes unresolved rows to the queue.
    """
    payload = dict(row or {})
    payload.update(kwargs)
    decision = raced_decision_for_write(payload)
    cur.execute(
        "UPDATE results SET raced = %s WHERE result_id = %s",
        (decision["stored_raced"], int(result_id)),
    )
    record_participation_decision(cur, int(result_id), str(regatta_id), decision, payload)
    return decision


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


def ensure_integrity_tables(conn=None, cur=None) -> None:
    own = False
    if cur is None:
        if conn is None:
            raise ValueError("ensure_integrity_tables requires conn or cur")
        cur = conn.cursor()
        own = True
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
    for stmt in (
        "GRANT ALL ON TABLE participation_flag_audit TO PUBLIC",
        "GRANT ALL ON TABLE participation_validation_queue TO PUBLIC",
        "GRANT ALL ON SEQUENCE participation_flag_audit_id_seq TO PUBLIC",
        "GRANT ALL ON SEQUENCE participation_validation_queue_id_seq TO PUBLIC",
        """
        CREATE OR REPLACE VIEW participation_validation_queue_public AS
        SELECT id, result_id, regatta_id, reason, current_raced, proposed_raced,
               status, created_at, evidence
        FROM participation_validation_queue
        """,
        "GRANT SELECT ON participation_validation_queue_public TO PUBLIC",
    ):
        try:
            cur.execute("SAVEPOINT integrity_grant")
            cur.execute(stmt)
            cur.execute("RELEASE SAVEPOINT integrity_grant")
        except Exception:
            try:
                cur.execute("ROLLBACK TO SAVEPOINT integrity_grant")
            except Exception:
                pass
    if own:
        conn.commit()
        cur.close()


def _cell_numeric_for_nett(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or (s.startswith("(") and s.endswith(")")):
        return None
    m = NUM_RE.search(s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except (TypeError, ValueError):
        return None


def _nett_from_race_scores(scores: Any, discard_count: Any = 0) -> Optional[float]:
    cells = _cells(scores)
    nums: List[float] = []
    for _k, val in cells:
        n = _cell_numeric_for_nett(val)
        if n is not None:
            nums.append(n)
    if not nums:
        return None
    try:
        d = int(discard_count or 0)
    except (TypeError, ValueError):
        d = 0
    if d > 0 and len(nums) > d:
        nums = sorted(nums)[d:]
    return round(sum(nums), 4)


def _score_format_issue(scores: Any) -> Optional[str]:
    if scores is None or scores in ("", {}, "null", "[]"):
        return None
    if isinstance(scores, str):
        raw = scores.strip()
        if not raw or raw in ("{}", "[]", "null"):
            return None
        try:
            json.loads(raw)
        except Exception:
            return "race_scores_not_json"
        return None
    if isinstance(scores, list):
        return None
    if isinstance(scores, dict):
        for k in scores.keys():
            ks = str(k)
            if RACE_KEY_RE.match(ks) or ks.lower() in ("elapsed", "corrected", "laps", "raw"):
                continue
            if not re.match(r"^[A-Za-z][A-Za-z0-9_-]{0,20}$", ks):
                return f"invalid_score_key:{ks}"
        return None
    return "race_scores_unknown_type"


def evaluate_publish_checks(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Nine named pre-publish checks. failed=True must block publishing."""
    errors: List[str] = []
    warnings: List[str] = []
    checks: Dict[str, str] = {name: "ok" for name in PUBLISH_CHECK_NAMES}

    def fail(name: str, msg: str) -> None:
        checks[name] = "fail"
        errors.append(f"{name}: {msg}")

    def warn(name: str, msg: str) -> None:
        if checks[name] == "ok":
            checks[name] = "warn"
        warnings.append(f"{name}: {msg}")

    rid = str(bundle.get("regatta_id") or "").strip()
    if not rid:
        fail("event_identity_duplicate", "missing_regatta_id")
        return {
            "ok": False,
            "failed": True,
            "errors": errors,
            "warnings": warnings,
            "checks": checks,
            "result_rows": 0,
            "scored_raced_rows": 0,
        }

    rows = list(bundle.get("results") or [])
    blocks = set(str(b) for b in (bundle.get("block_ids") or []) if b)
    n_child = int(bundle.get("child_result_count") or 0)
    n_queue = int(bundle.get("open_queue_count") or 0)
    status = str(bundle.get("result_status") or "")
    source_url = str(bundle.get("source_url") or "").strip()
    doc_hash = str(bundle.get("doc_hash") or "").strip()
    entry_sources = {str(r.get("entry_source") or "") for r in rows}

    # 1. Source document checksum
    live_like = bool(entry_sources & {"club_entry", "live", "sa_pilot", "manual_live"})
    if source_url and not doc_hash:
        warn("source_document_checksum", "source_url_without_doc_hash")
    elif not source_url and not doc_hash and not live_like and rows:
        warn("source_document_checksum", "no_source_checksum")

    # 2. Event identity / duplicate sail in one fleet
    seen_sails = {}
    for r in rows:
        bid = str(r.get("block_id") or "")
        sail = str(r.get("sail_number") or "").strip().upper()
        if not sail:
            continue
        key = (bid, sail)
        if key in seen_sails:
            fail("event_identity_duplicate", f"duplicate_sail {sail} in block {bid}")
            break
        seen_sails[key] = True

    # 3. SAS ID and canonical name
    for r in rows:
        if r.get("raced") is not True:
            continue
        helm = str(r.get("helm_name") or "").strip()
        sas = r.get("helm_sa_sailing_id")
        temp = str(r.get("helm_temp_id") or "").strip()
        if not helm:
            fail("sas_id_canonical_name", f"raced row {r.get('result_id')} has empty helm_name")
            break
        if not sas and not temp:
            warn("sas_id_canonical_name", f"raced row {r.get('result_id')} unmatched SAS ID")

    # 4. Race-score format
    for r in rows:
        issue = _score_format_issue(r.get("race_scores"))
        if issue:
            fail("race_score_format", f"result {r.get('result_id')} {issue}")
            break

    # 5. Individual participation
    n_null = sum(1 for r in rows if r.get("raced") is None)
    if n_null:
        fail("individual_participation", f"{n_null} results have raced NULL")
    if n_queue:
        fail("individual_participation", f"{n_queue} open participation queue rows")
    n_mismatch = 0
    n_blind = 0
    for r in rows:
        d = classify_result_participation(r)
        stored = r.get("raced")
        if d["queue"]:
            continue
        if d["raced"] is True and stored is not True:
            n_mismatch += 1
        elif d["raced"] is False and stored is True:
            n_mismatch += 1
        if stored is True:
            cells = _cells(r.get("race_scores"))
            timed = _nonempty_text(
                r.get("finish_time"), r.get("duration_time"), r.get("corrected_time"), r.get("delta_time")
            )
            points = _positive_number(r.get("total_points_raw")) or _positive_number(r.get("nett_points_raw"))
            if not cells and not timed and not points:
                try:
                    rs_n = int(r.get("races_sailed") or 0)
                except (TypeError, ValueError):
                    rs_n = 0
                if rs_n > 0 or r.get("rank") is not None:
                    n_blind += 1
    if n_mismatch:
        fail("individual_participation", f"{n_mismatch} raced flags disagree with classifier")
    if n_blind:
        fail("individual_participation", f"{n_blind} raced rows lack scores, times and points")

    # 6. Race and discard counts
    for r in rows:
        try:
            raced_n = int(r.get("races_sailed") or 0)
            disc = int(r.get("discard_count") or 0)
        except (TypeError, ValueError):
            continue
        if disc > raced_n > 0:
            fail("race_and_discard_counts", f"result {r.get('result_id')} discard_count {disc} > races_sailed {raced_n}")
            break

    # 7. Ranking / scoring checksum
    ranks_by_block: Dict[str, List[int]] = {}
    for r in rows:
        if r.get("rank") is None:
            continue
        try:
            rk = int(r.get("rank"))
        except (TypeError, ValueError):
            continue
        ranks_by_block.setdefault(str(r.get("block_id") or ""), []).append(rk)
    for bid, ranks in ranks_by_block.items():
        if len(ranks) != len(set(ranks)):
            fail("ranking_scoring_checksum", f"duplicate ranks in block {bid}")
            break
    for r in rows:
        nett = r.get("nett_points_raw")
        if nett is None or nett == "":
            continue
        calc = _nett_from_race_scores(r.get("race_scores"), r.get("discard_count"))
        if calc is None:
            continue
        try:
            if abs(float(nett) - calc) > 0.06:
                warn("ranking_scoring_checksum", f"result {r.get('result_id')} nett {nett} vs scores {calc}")
        except (TypeError, ValueError):
            continue

    # 8. Regatta status
    allowed_status = {
        "",
        "Provisional",
        "Final",
        "published",
        "Published",
        "event_page",
        "pending",
        "Unknown",
    }
    if status and status not in allowed_status:
        fail("regatta_status", f"invalid result_status {status}")
    if not rows and n_child == 0 and status in ("Final", "Provisional", "published", "Published"):
        fail("regatta_status", "complete_status_without_results_or_children")

    # 9. DB vs public page reconciliation
    if blocks:
        for r in rows:
            bid = str(r.get("block_id") or "")
            if bid and bid not in blocks:
                fail("db_public_reconciliation", f"orphan block_id {bid}")
                break
    n_scored = sum(
        1
        for r in rows
        if r.get("raced") is True and _cells(r.get("race_scores"))
    )

    failed = bool(errors)
    return {
        "ok": not failed,
        "failed": failed,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
        "result_rows": len(rows),
        "scored_raced_rows": n_scored,
        "open_queue_count": n_queue,
        "child_result_count": n_child,
    }


def fetch_publish_bundle(cur, regatta_id: str) -> Dict[str, Any]:
    rid = str(regatta_id or "").strip()
    bundle: Dict[str, Any] = {
        "regatta_id": rid,
        "results": [],
        "block_ids": [],
        "child_result_count": 0,
        "open_queue_count": 0,
        "result_status": "",
        "source_url": "",
        "doc_hash": "",
    }
    if not rid:
        return bundle
    try:
        cur.execute("SAVEPOINT pub_regatta_cols")
        cur.execute(
            """
            SELECT result_status, COALESCE(source_url,'') AS source_url,
                   COALESCE(doc_hash,'') AS doc_hash
            FROM regattas WHERE regatta_id = %s LIMIT 1
            """,
            (rid,),
        )
        reg = cur.fetchone() or {}
        cur.execute("RELEASE SAVEPOINT pub_regatta_cols")
    except Exception:
        try:
            cur.execute("ROLLBACK TO SAVEPOINT pub_regatta_cols")
        except Exception:
            pass
        cur.execute(
            """
            SELECT result_status, COALESCE(source_url,'') AS source_url
            FROM regattas WHERE regatta_id = %s LIMIT 1
            """,
            (rid,),
        )
        reg = cur.fetchone() or {}
    bundle["result_status"] = str(reg.get("result_status") or "")
    bundle["source_url"] = str(reg.get("source_url") or "")
    bundle["doc_hash"] = str(reg.get("doc_hash") or "")
    cur.execute(
        """
        SELECT result_id, regatta_id, block_id, rank, sail_number, helm_name,
               helm_sa_sailing_id, helm_temp_id, raced, races_sailed, discard_count,
               race_scores, total_points_raw, nett_points_raw,
               finish_time, duration_time, corrected_time, delta_time, laps,
               entry_source
        FROM results WHERE regatta_id = %s
        """,
        (rid,),
    )
    bundle["results"] = [dict(r) for r in (cur.fetchall() or [])]
    try:
        cur.execute("SELECT block_id FROM regatta_blocks WHERE regatta_id = %s", (rid,))
        bundle["block_ids"] = [r.get("block_id") for r in (cur.fetchall() or [])]
    except Exception:
        bundle["block_ids"] = []
    cur.execute(
        "SELECT COUNT(*) AS n FROM results WHERE regatta_id LIKE %s",
        (rid + "-%",),
    )
    bundle["child_result_count"] = int((cur.fetchone() or {}).get("n") or 0)
    try:
        cur.execute(
            """
            SELECT COUNT(*) AS n FROM participation_validation_queue
            WHERE status = 'OPEN' AND regatta_id = %s
            """,
            (rid,),
        )
        bundle["open_queue_count"] = int((cur.fetchone() or {}).get("n") or 0)
    except Exception:
        bundle["open_queue_count"] = 0
    return bundle


def validate_results_publish(cur, regatta_id: str) -> Dict[str, Any]:
    """Nine pre-publish checks. failed=True must block publishing."""
    return evaluate_publish_checks(fetch_publish_bundle(cur, regatta_id))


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
