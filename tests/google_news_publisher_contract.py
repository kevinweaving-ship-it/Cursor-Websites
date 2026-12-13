"""Google News section must expose HTML article links and NewsMediaOrganization."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    path = ROOT / "sailingsa" / "deploy" / "google_news_publisher.py"
    spec = importlib.util.spec_from_file_location("google_news_publisher", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GoogleNewsPublisherTests(unittest.TestCase):
    def test_hub_has_html_links_and_publisher(self):
        gnp = _load()
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            issue_dir = web / "sailing-roundup"
            issue_dir.mkdir()
            (issue_dir / "feed.json").write_text(
                json.dumps(
                    [
                        {
                            "headline": "Mirror Nationals, SA Sailing Youth Nationals",
                            "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
                            "published_at": "2026-12-13",
                            "series": "Live Event",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            stats = gnp.build_hub(web)
            page = (issue_dir / "index.html").read_text(encoding="utf-8")
            self.assertEqual(stats["items"], 1)
            self.assertIn('href="https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/"', page)
            self.assertIn("Mirror Nationals, SA Sailing Youth Nationals", page)
            self.assertIn("NewsMediaOrganization", page)
            self.assertIn("roundups.rss", page)
            self.assertIn("SSA_ARCHIVE_SHELL", page)

    def test_robots_googlebot_news(self):
        src = (ROOT / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("User-agent: Googlebot-News", src)
        self.assertIn("Allow: /sailing-roundup/", src)

    def test_homepage_gets_crawlable_issue_link(self):
        gnp = _load()
        page = '<div id="landing-dev1-home"><a href="/sailing-roundup/">Weekly Sailing Roundup archive</a></div>'
        items = [
            {
                "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
                "headline": "2026 Mirror Nationals Day 1 Results (13 Dec 2026) – Vaal Dam",
            }
        ]
        out = gnp.inject_homepage_live_news(page, items)
        self.assertIn('href="https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/"', out)
        self.assertIn("SSA_HOME_LIVE_NEWS", out)

    def test_notify_rebuilds_section(self):
        src = (ROOT / "sailingsa" / "deploy" / "notify_google_publication.py").read_text()
        self.assertIn("google_news_publisher", src)


if __name__ == "__main__":
    unittest.main()
