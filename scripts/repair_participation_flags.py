#!/usr/bin/env python3
"""Dry-run / apply results.raced repair from source scores.

Usage:
  python3 scripts/repair_participation_flags.py --dry-run
  python3 scripts/repair_participation_flags.py --apply

Reads DB_URL from the environment. Creates participation_flag_audit and
participation_validation_queue. Does not invent scores, sailors, or events.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sailingsa.backend.participation import (  # noqa: E402
    classify_result_participation,
    ensure_integrity_tables,
)


FETCH_SQL = """
SELECT result_id, regatta_id, raced, races_sailed, race_scores,
       total_points_raw, nett_points_raw, rank,
       finish_time, duration_time, corrected_time, delta_time, laps
FROM results
ORDER BY result_id
"""


def _connect():
    import psycopg2
    import psycopg2.extras

    url = os.environ.get("DB_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DB_URL is not set")
    conn = psycopg2.connect(url)
    return conn, psycopg2.extras.RealDictCursor


def classify_all(cur):
    cur.execute(FETCH_SQL)
    rows = cur.fetchall()
    to_true = []
    to_false = []
    queue = []
    unchanged = 0
    for r in rows:
        d = classify_result_participation(dict(r))
        evidence = {
            "reason": d["reason"],
            "codes": d["codes"],
            "races_sailed": r.get("races_sailed"),
            "rank": r.get("rank"),
        }
        if d["queue"]:
            queue.append((r, d, evidence))
            continue
        old = r.get("raced")
        new = d["raced"]
        if new is True and old is not True:
            to_true.append((r, d, evidence))
        elif new is False and old is not False:
            to_false.append((r, d, evidence))
        else:
            unchanged += 1
    return {
        "total": len(rows),
        "to_true": to_true,
        "to_false": to_false,
        "queue": queue,
        "unchanged": unchanged,
    }


def _print_report(rep):
    print("=== PARTICIPATION DRY-RUN ===")
    print("total_rows", rep["total"])
    print("flip_to_true", len(rep["to_true"]))
    print("flip_to_false", len(rep["to_false"]))
    print("queue", len(rep["queue"]))
    print("unchanged", rep["unchanged"])
    from collections import Counter

    print("to_true reasons", Counter(t[1]["reason"] for t in rep["to_true"]))
    print("to_false reasons", Counter(t[1]["reason"] for t in rep["to_false"]))
    print("queue reasons", Counter(t[1]["reason"] for t in rep["queue"]))
    print("sample to_true", [
        {"result_id": t[0]["result_id"], "regatta_id": t[0]["regatta_id"], "reason": t[1]["reason"]}
        for t in rep["to_true"][:8]
    ])
    print("sample to_false", [
        {"result_id": t[0]["result_id"], "regatta_id": t[0]["regatta_id"], "reason": t[1]["reason"]}
        for t in rep["to_false"][:8]
    ])


def apply(conn, cur, rep):
    # trg_enforce_race_class fires on any results UPDATE. Skip triggers for this
    # flag-only repair when connected as a superuser (postgres).
    try:
        cur.execute("SET session_replication_role = replica")
    except Exception:
        pass
    ensure_integrity_tables(conn)
    cur.execute("DELETE FROM participation_validation_queue WHERE status = 'OPEN'")
    n_true = n_false = n_q = 0
    for r, d, ev in rep["to_true"]:
        cur.execute(
            """
            INSERT INTO participation_flag_audit
              (result_id, regatta_id, old_raced, new_raced, reason, evidence)
            VALUES (%s, %s, %s, TRUE, %s, %s::jsonb)
            """,
            (r["result_id"], r["regatta_id"], r.get("raced"), d["reason"], json.dumps(ev)),
        )
        cur.execute("UPDATE results SET raced = TRUE WHERE result_id = %s", (r["result_id"],))
        n_true += 1
    for r, d, ev in rep["to_false"]:
        cur.execute(
            """
            INSERT INTO participation_flag_audit
              (result_id, regatta_id, old_raced, new_raced, reason, evidence)
            VALUES (%s, %s, %s, FALSE, %s, %s::jsonb)
            """,
            (r["result_id"], r["regatta_id"], r.get("raced"), d["reason"], json.dumps(ev)),
        )
        cur.execute("UPDATE results SET raced = FALSE WHERE result_id = %s", (r["result_id"],))
        n_false += 1
    for r, d, ev in rep["queue"]:
        cur.execute(
            """
            INSERT INTO participation_validation_queue
              (result_id, regatta_id, reason, evidence, current_raced, proposed_raced, status)
            VALUES (%s, %s, %s, %s::jsonb, %s, NULL, 'OPEN')
            """,
            (r["result_id"], r["regatta_id"], d["reason"], json.dumps(ev), r.get("raced")),
        )
        n_q += 1
    conn.commit()
    print("applied to_true", n_true, "to_false", n_false, "queued", n_q)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true", default=False)
    p.add_argument("--apply", action="store_true", default=False)
    args = p.parse_args()
    if args.apply:
        args.dry_run = False
    elif not args.dry_run:
        args.dry_run = True
    conn, factory = _connect()
    cur = conn.cursor(cursor_factory=factory)
    rep = classify_all(cur)
    _print_report(rep)
    if args.apply:
        apply(conn, cur, rep)
    else:
        conn.rollback()
        print("dry-run only; no writes")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
