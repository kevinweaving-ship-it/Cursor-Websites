"""Live Event Specials must appear in News sitemap and roundups.rss before Monday 06:00."""
from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SAST = ZoneInfo("Africa/Johannesburg")


def _load(name: str, path: Path):
    fake = sys.modules.get("psycopg2")
    if fake is None or not hasattr(fake, "extras"):
        fake = types.ModuleType("psycopg2")
        fake.extras = types.ModuleType("psycopg2.extras")
        sys.modules["psycopg2"] = fake
        sys.modules["psycopg2.extras"] = fake.extras
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class LiveSpecialSyndicationTests(unittest.TestCase):
    def test_news_sitemap_includes_future_monday_via_lastmod(self):
        sitemap = _load("sitemap_builder_news", ROOT / "utils" / "sitemap_builder.py")
        now = datetime(2026, 12, 13, 21, 0, tzinfo=SAST)
        xml, count = sitemap._build_news_urlset_xml(
            "https://sailingsa.co.za",
            [
                {
                    "path": "/sailing-roundup/issues/2026-12-14/",
                    "published": "2026-12-14",
                    "date_modified": "2026-12-13",
                    "lastmod": "2026-12-13",
                    "news_title": "Mirror Nationals, SA Sailing Youth Nationals",
                }
            ],
            now=now,
        )
        self.assertEqual(count, 1)
        self.assertIn("/sailing-roundup/issues/2026-12-14/", xml)
        self.assertIn("Mirror Nationals, SA Sailing Youth Nationals", xml)

    def test_news_sitemap_skips_stale_issues(self):
        sitemap = _load("sitemap_builder_news", ROOT / "utils" / "sitemap_builder.py")
        now = datetime(2026, 12, 13, 21, 0, tzinfo=SAST)
        xml, count = sitemap._build_news_urlset_xml(
            "https://sailingsa.co.za",
            [
                {
                    "path": "/sailing-roundup/issues/2026-12-07/",
                    "published": "2026-12-07",
                    "lastmod": "2026-12-07",
                    "news_title": "Last week",
                }
            ],
            now=now,
        )
        self.assertEqual(count, 0)
        self.assertNotIn("2026-12-07", xml)

    def test_roundup_rss_includes_live_special_before_monday(self):
        feeds = _load("syndication_feeds_news", ROOT / "utils" / "syndication_feeds.py")
        now = datetime(2026, 12, 13, 21, 0, tzinfo=SAST)
        published = feeds._roundup_rss_published(
            "2026-12-14",
            {"updated_at": "2026-12-13", "status": "live"},
            now,
        )
        self.assertIsNotNone(published)
        self.assertLessEqual(published, now)
        self.assertEqual(published.date().isoformat(), "2026-12-13")

    def test_roundup_rss_still_waits_for_unreleased_monday(self):
        feeds = _load("syndication_feeds_news", ROOT / "utils" / "syndication_feeds.py")
        now = datetime(2026, 12, 13, 21, 0, tzinfo=SAST)
        published = feeds._roundup_rss_published("2026-12-14", {}, now)
        self.assertIsNone(published)


if __name__ == "__main__":
    unittest.main()
