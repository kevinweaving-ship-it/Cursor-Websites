"""Upcoming landing cards: entry lists + Windsail Mirror count when a URL exists."""

from __future__ import annotations

import unittest
from pathlib import Path

from sailingsa.roundup.windsail import (
    apply_windsail_count,
    count_windsail_boats,
    windsail_url_for_regatta,
)

ROOT = Path(__file__).resolve().parents[3]
MIRROR_ID = "2026-12-13-ldyc-mirror-nationals"
YN_ID = "2026-12-16-ldyc-sa-sailing-youth-national-championship"


def _fn_src(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    start = text.find(f"def {name}")
    if start < 0:
        raise AssertionError(f"{name} missing in {path}")
    nxt = text.find("\ndef ", start + 4)
    return text[start : nxt if nxt > start else start + 2500]


class UpcomingClassEntriesTests(unittest.TestCase):
    def test_class_entries_counts_unraced_boats(self):
        src = _fn_src(ROOT / "api.py", "api_regatta_class_entries")
        self.assertNotIn("raced = TRUE", src)
        self.assertNotIn("raced IS TRUE", src)
        self.assertIn("COUNT(DISTINCT res.result_id)", src)
        self.assertIn("apply_windsail_count", src)

    def test_summary_entries_include_entry_lists(self):
        src = _fn_src(ROOT / "api.py", "_regatta_results_summary_payload")
        self.assertNotIn("AND raced IS TRUE", src)
        self.assertNotIn("WHEN res.raced IS TRUE", src)

    def test_landing_js_keeps_interest_and_paints_opti_chips(self):
        js = (ROOT / "js" / "landing-event-entries.js").read_text(encoding="utf-8")
        self.assertIn("/artwork/Class Logo/Optimist-A-Class-Logo.png", js)
        self.assertIn("/artwork/Class Logo/Optimist-B-Class-Logo.png", js)
        self.assertIn("sa-home-regatta-children-chip", js)
        self.assertIn("/class-entries", js)
        self.assertNotIn("hideInterestClassLogos", js)
        self.assertNotIn("eci-logos", js)
        self.assertIn("windsail_url", js)

    def test_youth_nationals_has_no_windsail_mirror_url(self):
        self.assertEqual(windsail_url_for_regatta(YN_ID), "")
        out = apply_windsail_count(
            {"optimist a": {"name": "Optimist A", "entries": 19}},
            YN_ID,
        )
        self.assertEqual(out["optimist a"]["entries"], 19)
        self.assertNotIn("mirror", out)

    def test_mirror_windsail_url_overrides_count(self):
        from sailingsa.roundup import windsail as windsail_mod

        href = windsail_url_for_regatta(MIRROR_ID)
        self.assertIn("sid=572", href)
        html = (
            '<td>Mirror</td><a href="resultsboat.php?sn=1&ci=Mirror">1</a>'
            '<td>Mirror</td><a href="resultsboat.php?sn=2&ci=Mirror">2</a>'
        )
        self.assertEqual(count_windsail_boats(html), 2)
        windsail_mod._CACHE[href] = (1e12, 21)
        out = apply_windsail_count(
            {"mirror": {"name": "Mirror", "entries": 1}},
            MIRROR_ID,
            href,
        )
        self.assertEqual(out["mirror"].get("windsail_url"), href)
        self.assertEqual(out["mirror"]["entries"], 21)

    def test_api_copy_stays_in_sync(self):
        a = _fn_src(ROOT / "api.py", "api_regatta_class_entries")
        b = _fn_src(ROOT / "api" / "api.py", "api_regatta_class_entries")
        self.assertNotIn("raced = TRUE", b)
        self.assertIn("apply_windsail_count", a)
        self.assertIn("apply_windsail_count", b)


if __name__ == "__main__":
    unittest.main()
