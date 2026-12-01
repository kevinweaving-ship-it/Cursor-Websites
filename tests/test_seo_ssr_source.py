"""Source contracts for sailor/class/boat SEO rendering in api.py."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"


class SeoSsrSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = API_PY.read_text(encoding="utf-8")

    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), (ROOT / "api" / "api.py").read_bytes())

    def test_unknown_sailor_returns_html_404(self):
        chunk = self.src.split("def _sailor_spa", 1)[1].split("def _class_spa", 1)[0]
        self.assertIn("return _html_not_found_page(\"Sailor\")", chunk)
        self.assertNotIn("raise HTTPException(status_code=404, detail=\"Sailor not found\")", chunk)
        helper = self.src.split("def _html_not_found_page", 1)[1].split("@app.get(\"/sailor/{slug}\")", 1)[0]
        self.assertIn("status_code=404", helper)
        self.assertIn("HTMLResponse(", helper)

    def test_sailor_ssr_recent_results_plain_html(self):
        self.assertIn("def _ssr_sailor_recent_results_html", self.src)
        self.assertIn('href="/regatta/', self.src.split("def _ssr_sailor_recent_results_html", 1)[1][:2500])
        self.assertIn("if len(items) >= 10", self.src)

    def test_class_ssr_not_hidden_until_heading_paints(self):
        chunk = self.src.split("def serve_class_spa", 1)[1].split("def _club_slug_from_name", 1)[0]
        self.assertIn("ssa-hide-ssr-entity", chunk)
        self.assertIn("_ssr_optimist_subfleet_html", chunk)
        overlay = (ROOT / "sailingsa" / "frontend" / "js" / "signup-overlay.js").read_text(encoding="utf-8")
        self.assertNotIn("#ssa-ssr-entity{display:none !important;}", overlay)

    def test_optimist_subfleets_are_queried_with_limit(self):
        chunk = self.src.split("def _ssr_optimist_subfleet_html", 1)[1].split("def serve_class_spa", 1)[0]
        self.assertIn("optimist-a", chunk)
        self.assertIn("optimist-b", chunk)
        self.assertIn("optimist-c", chunk)
        self.assertIn("LIMIT 30", chunk)

    def test_thin_boat_pages_noindex_follow(self):
        chunk = self.src.split("def boat_page", 1)[1].split("except HTTPException", 1)[0]
        self.assertIn("if len(results) < 2:", chunk)
        self.assertIn('_upsert_robots_meta(html, "noindex, follow")', chunk)
        self.assertNotIn("if not results:", chunk)

    def test_no_dob_in_new_ssr_helpers(self):
        for name in ("_ssr_sailor_recent_results_html", "_ssr_optimist_subfleet_html", "_html_not_found_page"):
            chunk = self.src.split(f"def {name}", 1)[1].split("\ndef ", 1)[0]
            self.assertNotRegex(chunk.lower(), r"\bdob\b")
            self.assertNotIn("date_of_birth", chunk.lower())
            self.assertNotIn("birth_date", chunk.lower())


if __name__ == "__main__":
    unittest.main()
