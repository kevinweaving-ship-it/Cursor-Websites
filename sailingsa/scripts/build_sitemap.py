#!/usr/bin/env python3
"""
Build sitemap index + child urlsets from Postgres (utils.sitemap_builder).

  export DB_URL='postgresql://...'
  python3 sailingsa/scripts/build_sitemap.py

Writes under sailingsa/frontend/: sitemap.xml (index), sitemap-core.xml, sitemap-regattas*.xml, etc.
Optional: SITEMAP_OUTPUT (path to sitemap.xml index), BASE_URL, SITEMAP_MAX_URLS_PER_FILE (default 50000).
"""
from __future__ import annotations

import os
import sys

_SAIL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SAIL_ROOT not in sys.path:
    sys.path.insert(0, _SAIL_ROOT)

import psycopg2  # noqa: E402
from utils.sitemap_builder import build_sitemap  # noqa: E402


def main() -> int:
    db_url = os.environ.get("DB_URL") or os.environ.get("DATABASE_URL")
    if not db_url:
        print("Set DB_URL or DATABASE_URL", file=sys.stderr)
        return 1
    repo_root = os.path.dirname(_SAIL_ROOT)
    default_out = os.path.join(repo_root, "sailingsa", "frontend", "sitemap.xml")
    out = os.path.abspath(os.environ.get("SITEMAP_OUTPUT", default_out))

    conn = psycopg2.connect(db_url)
    try:
        stats = build_sitemap(conn, output_path=out)
        if not stats or not stats.get("ok"):
            return 1
        print(f"OK index: {stats['index_path']}")
        print(f"Child sitemaps listed in index: {stats['child_sitemaps']}")
        print("Per-file URL counts:")
        for name, n in stats["by_file"].items():
            print(f"  {name}: {n}")
        print(f"Total URLs (all urlsets): {stats['total_urls']}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
