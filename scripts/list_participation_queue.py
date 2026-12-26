#!/usr/bin/env python3
"""Print OPEN participation_validation_queue rows (readable by any PUBLIC grant)."""
from __future__ import annotations

import json
import os
import sys

import psycopg2
import psycopg2.extras


def main():
    url = os.environ.get("DB_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DB_URL is not set")
    conn = psycopg2.connect(url)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT q.id, q.result_id, q.regatta_id, q.reason, q.current_raced, q.status,
                   q.created_at, r.rank, r.races_sailed, r.helm_name, r.sail_number
            FROM participation_validation_queue q
            LEFT JOIN results r ON r.result_id = q.result_id
            WHERE q.status = 'OPEN'
            ORDER BY q.regatta_id, q.id
            """
        )
    except Exception:
        cur.execute(
            """
            SELECT id, result_id, regatta_id, reason, current_raced, status, created_at
            FROM participation_validation_queue_public
            WHERE status = 'OPEN'
            ORDER BY regatta_id, id
            """
        )
    rows = cur.fetchall()
    print(json.dumps([dict(r) for r in rows], default=str, indent=2))
    print("open_count", len(rows), file=sys.stderr)
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
