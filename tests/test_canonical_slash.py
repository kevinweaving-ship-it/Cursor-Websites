"""Trailing-slash variants of no-slash URLs must 301, not 307."""
from __future__ import annotations

import unittest
from pathlib import Path

from utils.canonical_slash import no_slash_canonical_redirect_path as dest

ROOT = Path(__file__).resolve().parents[1]


class CanonicalSlashTests(unittest.TestCase):
    def test_no_slash_canonicals_strip(self):
        self.assertEqual(dest("/events/"), "/events")
        self.assertEqual(dest("/club/hmyc/"), "/club/hmyc")
        self.assertEqual(dest("/sailor/jane-doe/"), "/sailor/jane-doe")
        self.assertEqual(dest("/class/optimist/"), "/class/optimist")
        self.assertEqual(dest("/regatta/2026-11-30-foo/"), "/regatta/2026-11-30-foo")

    def test_canonical_slash_directories_untouched(self):
        self.assertIsNone(dest("/sailing-roundup/"))
        self.assertIsNone(dest("/sailing-roundup/issues/2026-11-30/"))
        self.assertIsNone(dest("/marketplace/"))
        self.assertIsNone(dest("/marketplace/l/abc/"))
        self.assertIsNone(dest("/guides/"))
        self.assertIsNone(dest("/guides/ilca/"))
        self.assertIsNone(dest("/guides/some-guide/"))

    def test_already_canonical_or_root(self):
        self.assertIsNone(dest("/"))
        self.assertIsNone(dest("/events"))
        self.assertIsNone(dest("/club/hmyc"))
        self.assertIsNone(dest(""))
        self.assertIsNone(dest("/sailing-roundup/issues/2026-11-30"))

    def test_api_py_middleware_uses_301(self):
        src = (ROOT / "api.py").read_text(encoding="utf-8")
        self.assertIn("def permanent_trailing_slash_redirect", src)
        chunk = src.split("def permanent_trailing_slash_redirect", 1)[1].split("def _canonical_base_url", 1)[0]
        self.assertIn("status_code=301", chunk)
        self.assertNotIn("status_code=307", chunk)
        self.assertEqual((ROOT / "api.py").read_bytes(), (ROOT / "api" / "api.py").read_bytes())


if __name__ == "__main__":
    unittest.main()
