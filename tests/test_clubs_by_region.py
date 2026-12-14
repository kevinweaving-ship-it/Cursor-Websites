""" /clubs/<region> hubs from clubs.province; /clubs directory stays visually unchanged. """
from __future__ import annotations

import unittest
from pathlib import Path

from utils.club_regions import (
    CLUB_REGION_PAGES,
    club_matches_region,
    club_region_sitemap_paths,
)

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
SITEMAP_COPIES = (
    ROOT / "utils" / "sitemap_builder.py",
    ROOT / "sailingsa" / "utils" / "sitemap_builder.py",
)


class ClubsByRegionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = API_PY.read_text(encoding="utf-8")

    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), (ROOT / "api" / "api.py").read_bytes())

    def test_requested_and_province_slugs(self):
        slugs = [s for s, _n in CLUB_REGION_PAGES]
        for required in (
            "western-cape",
            "gauteng",
            "kwazulu-natal",
            "eastern-cape",
            "garden-route",
            "west-coast",
        ):
            self.assertIn(required, slugs)
        self.assertTrue(club_matches_region("gauteng", province="Gauteng", fullname="Victoria Lake Club"))
        self.assertFalse(club_matches_region("gauteng", province="Western Cape", fullname="Royal Cape Yacht Club"))
        self.assertTrue(
            club_matches_region(
                "garden-route",
                province="Western Cape",
                fullname="Knysna Yacht Club",
                club_slug="knysna-yacht-club",
            )
        )
        self.assertFalse(
            club_matches_region(
                "garden-route",
                province="Western Cape",
                fullname="Royal Cape Yacht Club",
                club_slug="royal-cape-yacht-club",
            )
        )
        self.assertTrue(
            club_matches_region(
                "west-coast",
                province="Western Cape",
                fullname="Langebaan Yacht Club",
                club_slug="langebaan-yacht-club",
            )
        )

    def test_route_and_lowercase_club_links(self):
        self.assertIn('@app.get("/clubs/{region}", response_class=HTMLResponse)', self.src)
        chunk = self.src.split("def _clubs_region_page_html", 1)[1].split("def clubs_region_page", 1)[0]
        self.assertIn('href="/club/{slug_c}"', chunk)
        self.assertIn(".lower()", self.src.split("def _directory_clubs_region_rows", 1)[1][:2500])
        self.assertIn('f"Sailing Clubs in {region_name} | SailingSA"', chunk)
        self.assertIn("_html_with_gold_header", chunk)

    def test_clubs_directory_has_no_region_nav(self):
        clubs = self.src.split("def _directory_clubs_page", 1)[1].split("def _club_region_lib", 1)[0]
        self.assertNotIn("/clubs/western-cape", clubs)
        self.assertNotIn("garden-route", clubs)
        self.assertIn('_directory_logo_grid_inner_html("Clubs"', clubs)

    def test_sitemap_clubs_includes_region_paths(self):
        paths = club_region_sitemap_paths()
        a, b = (p.read_text(encoding="utf-8") for p in SITEMAP_COPIES)
        self.assertEqual(SITEMAP_COPIES[0].read_bytes(), SITEMAP_COPIES[1].read_bytes())
        for path in paths:
            self.assertIn(f'"{path}"', a)
            self.assertIn(f'"{path}"', b)

    def test_admin_auth_marker_untouched(self):
        self.assertIn('DEPLOY_MARKER = "2026-12-14-SIGNUP-CLAIM"', self.src)


if __name__ == "__main__":
    unittest.main()
