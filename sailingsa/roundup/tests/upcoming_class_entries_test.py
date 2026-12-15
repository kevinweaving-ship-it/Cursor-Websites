"""Upcoming landing cards must count unraced entry lists (Youth Nationals Opti A/B)."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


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

    def test_summary_entries_include_entry_lists(self):
        src = _fn_src(ROOT / "api.py", "_regatta_results_summary_payload")
        self.assertNotIn("AND raced IS TRUE", src)
        self.assertNotIn("WHEN res.raced IS TRUE", src)

    def test_landing_js_uses_existing_opti_logos_and_chips(self):
        js = (ROOT / "js" / "landing-event-entries.js").read_text(encoding="utf-8")
        self.assertIn("/artwork/Class Logo/Optimist-A-Class-Logo.png", js)
        self.assertIn("/artwork/Class Logo/Optimist-B-Class-Logo.png", js)
        self.assertIn("sa-home-regatta-children-chip", js)
        self.assertIn("/class-entries", js)
        self.assertIn("eci-logos", js)
        self.assertIn("sa-home-regatta-chip-n", js)

    def test_api_copy_stays_in_sync(self):
        a = _fn_src(ROOT / "api.py", "api_regatta_class_entries")
        b = _fn_src(ROOT / "api" / "api.py", "api_regatta_class_entries")
        self.assertNotIn("raced = TRUE", b)
        self.assertIn("COUNT(DISTINCT res.result_id)", a)
        self.assertIn("COUNT(DISTINCT res.result_id)", b)


if __name__ == "__main__":
    unittest.main()
