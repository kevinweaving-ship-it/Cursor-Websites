"""Sitemap-core must not list login/signup; boats sitemap stays conservative."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITEMAP_COPIES = (
    ROOT / "utils" / "sitemap_builder.py",
    ROOT / "sailingsa" / "utils" / "sitemap_builder.py",
)
AUTH_PATHS = ("/login.html", "/login", "/signup.html", "/signup")


def _core_paths_literal(src: str) -> list[str]:
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "build_sitemap":
            for stmt in ast.walk(node):
                if (
                    isinstance(stmt, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "core_paths" for t in stmt.targets)
                    and isinstance(stmt.value, ast.List)
                ):
                    return [ast.literal_eval(elt) for elt in stmt.value.elts]
    raise AssertionError("core_paths not found")


class SitemapBuilderSeoTests(unittest.TestCase):
    def test_copies_stay_identical(self):
        a, b = (p.read_bytes() for p in SITEMAP_COPIES)
        self.assertEqual(a, b)

    def test_core_paths_omit_login_and_signup(self):
        for path in SITEMAP_COPIES:
            src = path.read_text(encoding="utf-8")
            core = _core_paths_literal(src)
            for banned in AUTH_PATHS:
                self.assertNotIn(banned, core, path)
            self.assertIn("/boats", core, path)
            self.assertIn("/events", core, path)
            self.assertIn("/guides/", core, path)
            self.assertIn("/sailing-calendar-2027", core, path)

    def test_clubs_sitemap_lists_region_hubs(self):
        for path in SITEMAP_COPIES:
            src = path.read_text(encoding="utf-8")
            chunk = src.split("write_chunked(\"sitemap-clubs\"", 1)[0]
            self.assertIn('"/clubs/western-cape"', chunk)
            self.assertIn('"/clubs/garden-route"', chunk)
            self.assertIn('"/clubs/west-coast"', chunk)

    def test_urlset_denies_login_signup(self):
        for path in SITEMAP_COPIES:
            src = path.read_text(encoding="utf-8")
            for banned in AUTH_PATHS:
                self.assertIn(f'"{banned}"', src, path)

    def test_boats_query_requires_two_results_matching_html_noindex(self):
        where = "(SELECT COUNT(*) FROM results r WHERE r.boat_id = b.boat_id) >= 2"
        for path in SITEMAP_COPIES:
            src = path.read_text(encoding="utf-8")
            self.assertIn("BOAT_SITEMAP_MIN_RESULTS = 2", src, path)
            start = src.index("def _fetch_boats_with_results")
            chunk = src[start : src.index("def _fetch_marketplace_entries")]
            self.assertIn(where, chunk, path)
            self.assertNotIn("boat_names", chunk, path)
            self.assertNotIn("recorded boat name", chunk, path)


if __name__ == "__main__":
    unittest.main()
