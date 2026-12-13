"""New and updated public URLs must notify Google (not wait for sitemap cron)."""
from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_watch():
    if "psycopg2" not in sys.modules or not hasattr(sys.modules["psycopg2"], "extras"):
        fake = types.ModuleType("psycopg2")
        fake.extras = types.ModuleType("psycopg2.extras")
        sys.modules["psycopg2"] = fake
        sys.modules["psycopg2.extras"] = fake.extras
    path = ROOT / "sailingsa" / "deploy" / "gsc-publication-watch.py"
    spec = importlib.util.spec_from_file_location("gsc_publication_watch", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GoogleUrlNotifyTests(unittest.TestCase):
    def test_notify_script_exists(self):
        path = ROOT / "sailingsa" / "deploy" / "notify_google_publication.py"
        src = path.read_text(encoding="utf-8")
        self.assertIn("sitemap-news.xml", src)
        self.assertIn("submit_sitemap", src)
        self.assertIn("--auto-live", src)
        self.assertIn("patch_homepage_live_news", src)

    def test_watch_content_update_is_light(self):
        watch = _load_watch()
        rows = [["regattas", 10, 1], ["results", 20, 4]]
        prev = [rows, ["2026-12-14"], [], None, [["2026-12-14", 1]]]
        curr = [rows, ["2026-12-14"], [], None, [["2026-12-14", 2]]]
        self.assertEqual(watch.classify(prev, curr), "light")

    def test_watch_new_issue_is_full(self):
        watch = _load_watch()
        rows = [["regattas", 10, 1], ["results", 20, 4]]
        prev = [rows, ["2026-12-07"], [], None, []]
        curr = [rows, ["2026-12-07", "2026-12-14"], [], None, []]
        self.assertEqual(watch.classify(prev, curr), "full")

    def test_watch_new_sailor_insert_is_full(self):
        watch = _load_watch()
        prev = [[["sas_id_personal", 100, 0]], ["2026-12-14"], [], None, []]
        curr = [[["sas_id_personal", 101, 0]], ["2026-12-14"], [], None, []]
        self.assertEqual(watch.classify(prev, curr), "full")

    def test_cursor_rule_is_always_apply(self):
        src = (ROOT / ".cursor" / "rules" / "google-url-notify.mdc").read_text()
        self.assertIn("alwaysApply: true", src)
        self.assertIn("notify_google_publication.py", src)

    def test_publish_weekend_calls_notify(self):
        src = (ROOT / "sailingsa" / "deploy" / "sailing-roundup-app" / "publish_weekend.py").read_text()
        self.assertIn("notify_google_publication.py", src)
        self.assertNotIn("def _notify_google_sitemap", src)


if __name__ == "__main__":
    unittest.main()
