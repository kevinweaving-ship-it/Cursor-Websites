"""Live results must be in the first HTML response Google fetches."""
from __future__ import annotations

import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SAST = ZoneInfo("Africa/Johannesburg")


class LiveGoogleIndexTests(unittest.TestCase):
    def setUp(self):
        import sys

        sys.path.insert(0, str(ROOT))
        from sailingsa.backend import live_google_index as lgi

        self.lgi = lgi
        self.fleets = [
            {
                "rows": [
                    {
                        "rank": 1,
                        "helm_name": "Grant Ekermans",
                        "helm_slug": "grant-ekermans",
                        "boat_name": "Soul Surfer",
                        "sail_number": "70846",
                        "club": "TSC",
                        "nett": 4,
                        "race_scores": {"R1": "2", "R2": "1", "R3": "1"},
                    },
                    {
                        "rank": 2,
                        "helm_name": "Mark Hawksworth",
                        "helm_slug": "mark-hawksworth",
                        "nett": 7,
                        "race_scores": {"R1": "1", "R2": "3", "R3": "3"},
                    },
                    {
                        "rank": 3,
                        "helm_name": "Luke Liebrecht",
                        "helm_slug": "luke-liebrecht",
                        "nett": 12,
                        "race_scores": {"R1": "4", "R2": "4", "R3": "4"},
                    },
                ]
            }
        ]

    def test_title_has_day_results_vaal_and_date(self):
        title = self.lgi.page_title(
            "2026 Mirror Nationals",
            "2026-12-13",
            "LDYC - Lake Deneys Yacht Club",
            "",
            "Free State",
            "2026-12-13-ldyc-mirror-nationals",
            now=datetime(2026, 12, 13, 23, 0, tzinfo=SAST),
            as_at_time=datetime(2026, 12, 13, 17, 14, tzinfo=SAST),
        )
        self.assertIn("Day 1 Results", title)
        self.assertIn("13 Dec 2026", title)
        self.assertIn("Vaal Dam", title)
        self.assertIn("Lake Deneys Yacht Club", title)
        self.assertEqual(title.count("Lake Deneys Yacht Club"), 1)

    def test_day_label_stays_on_score_date_after_midnight(self):
        title = self.lgi.page_title(
            "2026 Mirror Nationals",
            "2026-12-13",
            "Lake Deneys Yacht Club",
            "Vaal Dam",
            "Free State",
            "2026-12-13-ldyc-mirror-nationals",
            now=datetime(2026, 12, 14, 0, 38, tzinfo=SAST),
            as_at_time=datetime(2026, 12, 13, 17, 14, tzinfo=SAST),
        )
        self.assertIn("Day 1 Results", title)
        self.assertNotIn("Day 2", title)
        self.assertIn("13 Dec 2026", title)

    def test_ssr_leaderboard_contains_grant_not_waiting(self):
        html = self.lgi.ssr_leaderboard_html(
            "2026-12-13-ldyc-mirror-nationals",
            self.fleets,
            datetime(2026, 12, 13, 17, 14, tzinfo=SAST),
        )
        self.assertIn("Grant Ekermans", html)
        self.assertIn("/sailor/grant-ekermans", html)
        self.assertIn("data-mm-lb-list", html)
        self.assertNotIn("Waiting for race scores", html)
        self.assertIn("17:14", html)

    def test_roundup_link_is_crawlable_anchor(self):
        html = self.lgi.roundup_link_html(
            "2026-12-13-ldyc-mirror-nationals",
            label="2026 Mirror Nationals Day 1 Results — Grant Ekermans, Vaal Dam",
        )
        self.assertIn('href="/sailing-roundup/issues/2026-12-14/"', html)
        self.assertIn("Grant Ekermans", html)
        self.assertIn("<a href=", html)

    def test_sports_event_has_performer_and_deneysville(self):
        ld = self.lgi.enrich_sports_event(
            {},
            display_name="2026 Mirror Nationals",
            start_date="2026-12-13",
            end_date="2026-12-15",
            host_club="LDYC - Lake Deneys Yacht Club",
            venue="",
            province="Free State",
            regatta_id="2026-12-13-ldyc-mirror-nationals",
            fleets=self.fleets,
            as_at_time=datetime(2026, 12, 13, 17, 14, tzinfo=SAST),
            canonical_url="https://sailingsa.co.za/regatta/2026-12-13-ldyc-mirror-nationals",
        )
        self.assertEqual(ld["@type"], "SportsEvent")
        self.assertEqual(ld["location"]["address"]["addressLocality"], "Deneysville")
        self.assertIn("Vaal Dam", ld["location"]["name"])
        self.assertEqual(ld["performer"][0]["name"], "Grant Ekermans")
        self.assertIn("T17:14:00+02:00", ld["dateModified"])

    def test_cache_headers_are_short_lived(self):
        headers = self.lgi.html_cache_headers(datetime(2026, 12, 13, 17, 14, tzinfo=SAST))
        self.assertEqual(headers["Cache-Control"], "public, max-age=60, must-revalidate")
        self.assertIn("Last-Modified", headers)
        spaced = self.lgi.html_cache_headers("2026-12-13 17:14:00")
        self.assertIn("15:14:00 GMT", spaced["Last-Modified"])

    def test_regatta_route_keeps_cache_headers(self):
        src = (ROOT / "api.py").read_text(encoding="utf-8")
        self.assertIn("add_default_site_header(html)", src)
        self.assertIn("if k.lower() not in (\"content-length\", \"content-type\")", src)
        self.assertIn("headers=hdrs", src)

    def test_w3c_lastmod_is_iso_datetime(self):
        stamp = self.lgi.w3c_lastmod("2026-12-13T17:14:00+02:00")
        self.assertTrue(stamp.startswith("2026-12-13T17:14:00"))
        self.assertIn("+02:00", stamp)

    def test_homepage_live_news_is_anchors(self):
        html = self.lgi.homepage_live_news_html(
            [
                {
                    "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
                    "headline": "2026 Mirror Nationals Day 1 Results (13 Dec 2026) – Vaal Dam",
                }
            ]
        )
        self.assertIn('href="https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/"', html)
        self.assertIn("SSA_HOME_LIVE_NEWS", html)


if __name__ == "__main__":
    unittest.main()
