#!/usr/bin/env python3
"""Expire every row in public.user_sessions.

Default is dry-run (prints SQL, does not connect). Pass --execute to run
against DB_URL. Do not run until the admin-auth deploy is live; this logs
everyone out, including super_admin.

There is no separate remember-me table: the `session` cookie is a 30-day
user_sessions.session_id. Invalidating that table invalidates remember-me.
"""
from __future__ import annotations

import argparse
import os
import sys

SQL_EXPIRE = """
UPDATE public.user_sessions
SET expires_at = NOW() - INTERVAL '1 second'
WHERE expires_at > NOW()
   OR expires_at IS NULL
"""

SQL_LOGOUT = """
UPDATE public.user_sessions
SET logout_time = COALESCE(logout_time, NOW())
WHERE logout_time IS NULL
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Run against DB_URL. Default is dry-run (print only).",
    )
    parser.add_argument(
        "--db-url",
        default=os.getenv("DB_URL", ""),
        help="Postgres URL. Defaults to $DB_URL.",
    )
    args = parser.parse_args()

    print("Will expire all public.user_sessions rows (session cookie = session_id).")
    print("SQL:")
    print(SQL_EXPIRE.strip())
    print(SQL_LOGOUT.strip())
    print()

    if not args.execute:
        print("Dry-run only. Re-run with --execute after api.py is live.")
        print("Example (on the Mac that deploys):")
        print("  DB_URL='postgresql://...' python3 scripts/invalidate_all_sessions.py --execute")
        return 0

    db_url = (args.db_url or "").strip()
    if not db_url:
        print("ERROR: --execute requires DB_URL or --db-url", file=sys.stderr)
        return 2

    try:
        import psycopg2
    except ImportError:
        print("ERROR: psycopg2 is required for --execute", file=sys.stderr)
        return 2

    conn = psycopg2.connect(db_url)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'user_sessions'
                  AND column_name = 'logout_time'
            )
            """
        )
        has_logout = bool(cur.fetchone()[0])
        cur.execute(SQL_EXPIRE)
        n_expire = cur.rowcount
        n_logout = 0
        if has_logout:
            cur.execute(SQL_LOGOUT)
            n_logout = cur.rowcount
        conn.commit()
        print(f"Updated expires_at on {n_expire} row(s).")
        if has_logout:
            print(f"Set logout_time on {n_logout} row(s).")
        print("Done. Every browser must log in again.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
