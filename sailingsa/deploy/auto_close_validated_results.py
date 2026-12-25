#!/usr/bin/env python3
"""Close ended low-point results when checksum and validation pass.

Sets regattas.result_status and results.result_status to Final.
Keeps the existing as_at_time. Does not invent a snapshot time.
Skips events that are still running, have no rows, fail checksum,
have incomplete ranks, or are not low-point sheets.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

SAST = timezone(timedelta(hours=2))
REGATTA_ID = "2026-12-16-ldyc-sa-sailing-youth-national-championship"
SINCE = os.environ.get("AUTO_CLOSE_SINCE", "2026-12-01")
NUM = re.compile(r"-?\d+(?:\.\d+)?")
LOW_POINT = re.compile(r"appendix\s*a|low\s*point", re.I)


def psql(sql: str) -> list[list[str]]:
    r = subprocess.run(
        ["sudo", "-u", "postgres", "psql", "-d", "sailors_master", "-At", "-F", "\t", "-c", sql],
        capture_output=True,
        text=True,
    )
    if r.returncode:
        raise SystemExit(r.stderr.strip() or "psql failed")
    return [line.split("\t") for line in r.stdout.splitlines() if line]


def pts(raw: str):
    s = str(raw or "").strip()
    discarded = s.startswith("(") and s.endswith(")")
    if discarded:
        s = s[1:-1].strip()
    m = NUM.search(s)
    if not m:
        return None, discarded
    return float(m.group(0)), discarded


def checksum_event(regatta_id: str) -> tuple[bool, str]:
    rows = psql(
        f"""
        SELECT class_canonical, rank, race_scores::text, total_points_raw, nett_points_raw,
               discard_count, races_sailed, helm_sa_sailing_id, helm_temp_id,
               crew_name, crew_sa_sailing_id, crew_temp_id
        FROM results
        WHERE regatta_id = '{regatta_id}'
        ORDER BY class_canonical, rank
        """
    )
    if not rows:
        return False, "no results"
    fleets: dict[str, list[int]] = {}
    for klass, rank, scores, total, nett, disc, races, helm_sas, helm_temp, crew_name, crew_sas, crew_temp in rows:
        if not (helm_sas or helm_temp):
            return False, f"{klass} rank {rank} helm unmatched"
        if (crew_name or "").strip() and not (crew_sas or crew_temp):
            return False, f"{klass} rank {rank} crew unmatched"
        try:
            sc = json.loads(scores)
            races_n = int(races)
            disc_n = int(disc or 0)
            total_n = float(total)
            nett_n = float(nett)
            rank_n = int(rank)
        except Exception:
            return False, f"{klass} rank {rank} unreadable scores"
        vals = []
        discarded_sum = 0.0
        dcount = 0
        for i in range(1, races_n + 1):
            key = f"R{i}"
            if key not in sc:
                return False, f"{klass} rank {rank} missing {key}"
            p, discarded = pts(sc[key])
            if p is None:
                return False, f"{klass} rank {rank} unparsed {key}"
            vals.append(p)
            if discarded:
                dcount += 1
                discarded_sum += p
        tot = round(sum(vals), 1)
        net = round(tot - discarded_sum, 1)
        if abs(tot - total_n) > 0.05 or abs(net - nett_n) > 0.05 or dcount != disc_n:
            return False, f"{klass} rank {rank} checksum total {tot}/{total_n} nett {net}/{nett_n}"
        fleets.setdefault(klass or "", []).append(rank_n)
    for klass, ranks in fleets.items():
        ranks = sorted(ranks)
        if ranks != list(range(1, len(ranks) + 1)):
            return False, f"{klass} ranks incomplete"
    return True, f"{len(rows)} rows checksum ok"


def candidates(only: str | None) -> list[list[str]]:
    where = f"rg.regatta_id = '{only}'" if only else f"rg.end_date >= '{SINCE}'"
    return psql(
        f"""
        SELECT rg.regatta_id, COALESCE(rg.result_status,''), COALESCE(rg.scoring_system,''),
               rg.end_date::text, COALESCE(rg.as_at_time::text,''),
               COALESCE(b.scoring_system,'')
        FROM regattas rg
        LEFT JOIN LATERAL (
            SELECT scoring_system FROM regatta_blocks
            WHERE regatta_id = rg.regatta_id AND COALESCE(scoring_system,'') <> ''
            LIMIT 1
        ) b ON TRUE
        WHERE {where}
          AND rg.end_date IS NOT NULL
          AND EXISTS (SELECT 1 FROM results r WHERE r.regatta_id = rg.regatta_id)
        ORDER BY rg.end_date, rg.regatta_id
        """
    )


def ended(end_date: str) -> bool:
    today = datetime.now(SAST).date()
    end = datetime.strptime(end_date, "%Y-%m-%d").date()
    if end < today:
        return True
    if end == today and datetime.now(SAST).hour > 18 or (end == today and datetime.now(SAST).hour == 18 and datetime.now(SAST).minute >= 30):
        return True
    return False


def close_event(regatta_id: str) -> None:
    psql(
        f"""
        UPDATE regattas
        SET result_status = 'Final', updated_at = now()
        WHERE regatta_id = '{regatta_id}';
        UPDATE results
        SET result_status = 'Final'
        WHERE regatta_id = '{regatta_id}';
        """
    )


def main() -> int:
    only = None
    dry = "--dry-run" in sys.argv
    for arg in sys.argv[1:]:
        if arg.startswith("--regatta="):
            only = arg.split("=", 1)[1].strip()
            if not re.fullmatch(r"[A-Za-z0-9._-]+", only or ""):
                raise SystemExit("invalid regatta id")
    closed = []
    skipped = []
    for regatta_id, status, scoring, end_date, as_at, block_scoring in candidates(only):
        if status.lower().startswith("final"):
            skipped.append((regatta_id, "already Final"))
            continue
        if not ended(end_date):
            skipped.append((regatta_id, "event not ended"))
            continue
        if not as_at:
            skipped.append((regatta_id, "as_at_time missing"))
            continue
        score_label = scoring or block_scoring
        if score_label and not LOW_POINT.search(score_label) and "appendix" not in score_label.lower():
            # Empty scoring still allowed when the sheet checksums as low point.
            if score_label.strip():
                skipped.append((regatta_id, f"scoring {score_label} is not low point"))
                continue
        ok, note = checksum_event(regatta_id)
        if not ok:
            skipped.append((regatta_id, note))
            continue
        if dry:
            closed.append((regatta_id, "would close: " + note))
            continue
        close_event(regatta_id)
        closed.append((regatta_id, note))
    print(json.dumps({"closed": closed, "skipped": skipped}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
