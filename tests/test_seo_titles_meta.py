"""SEO titles/meta only: document title and og tags, not visible H1/layout."""
from __future__ import annotations

import html as html_module
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
ROUNDUP_COPIES = (
    ROOT / "sailing-roundup" / "index.html",
    ROOT / "sailingsa" / "frontend" / "sailing-roundup" / "index.html",
)


class SeoTitlesMetaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = API_PY.read_text(encoding="utf-8")

    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), (ROOT / "api" / "api.py").read_bytes())

    def test_directory_h1_stays_visible_page_title(self):
        chunk = self.src.split("def _directory_page_html", 1)[1].split("def _directory_sailors_page", 1)[0]
        self.assertIn('document_title: Optional[str] = None', chunk)
        self.assertIn("<h1>\"\"\" + html_module.escape(page_title)", chunk)
        self.assertIn("seo_title = (document_title or page_title)", chunk)
        self.assertIn("_fb_og_head_for(\"directory\", href_key, seo_title, seo_desc", chunk)

    def test_sailors_regattas_clubs_seo_titles(self):
        self.assertIn('_SAILORS_SEO_TITLE = "South African Sailors – Results & Rankings | SailingSA"', self.src)
        self.assertIn('_REGATTAS_SEO_TITLE = "Sailing Regattas & Results in South Africa | SailingSA"', self.src)
        self.assertIn('_CLUBS_SEO_TITLE = "Sailing & Yacht Clubs in South Africa | SailingSA"', self.src)
        sailors = self.src.split("def _directory_sailors_page", 1)[1].split("def _directory_sailors_page_head", 1)[0]
        self.assertIn('"South African Sailors"', sailors)
        self.assertIn("document_title=_SAILORS_SEO_TITLE", sailors)
        regattas = self.src.split("def _directory_regattas_page", 1)[1].split("def _directory_clubs_page", 1)[0]
        self.assertIn('"Regattas"', regattas)
        self.assertIn("document_title=_REGATTAS_SEO_TITLE", regattas)
        self.assertIn("2026/2027", self.src.split("_REGATTAS_SEO_DESC =", 1)[1][:400])
        clubs = self.src.split("def _directory_clubs_page", 1)[1].split("def quals_canonical_redirect", 1)[0]
        self.assertIn('_directory_logo_grid_inner_html("Clubs"', clubs)
        self.assertIn("_html_with_gold_header(_CLUBS_SEO_TITLE, inner, extra_head)", clubs)
        self.assertIn("Cape Town, Gauteng/Vaal", self.src)

    def test_yearly_events_meta_description_only(self):
        chunk = self.src.split("def _yearly_events_page_html", 1)[1].split("def yearly_events_page", 1)[0]
        self.assertIn("<title>Yearly Events – SailingSA</title>", chunk)
        self.assertIn("<h1 class=\"section-title\">Yearly Events</h1>", chunk)
        self.assertIn("_YEARLY_EVENTS_SEO_DESC", chunk)
        self.assertIn("Lipton Cup", self.src.split("_YEARLY_EVENTS_SEO_DESC =", 1)[1][:350])
        self.assertIn('property="og:title"', chunk)
        self.assertIn('property="og:description"', chunk)

    def test_marketplace_rewrites_head_not_body(self):
        self.assertIn("def marketplace_index_seo", self.src)
        self.assertIn("def _upsert_seo_head", self.src)
        self.assertIn('@app.get("/marketplace/", response_class=HTMLResponse)', self.src)
        nginx = (ROOT / "sailingsa" / "deploy" / "nginx-live-sites-enabled-sailingsa.conf").read_text(encoding="utf-8")
        self.assertIn("location = /marketplace/ {", nginx)
        self.assertIn("proxy_pass http://127.0.0.1:8000", nginx.split("location = /marketplace/ {", 1)[1][:400])
        helper = self.src.split("def _upsert_seo_head", 1)[1].split("_MARKETPLACE_SEO_TITLE", 1)[0]
        self.assertIn("og:title", helper)
        self.assertIn("og:description", helper)
        self.assertNotIn("h1", helper.lower())

    def test_club_title_falls_back_without_place(self):
        from typing import Optional

        ns = {"re": re, "Optional": Optional}
        start = self.src.index("def _club_seo_place")
        end = self.src.index("def _club_page_class_href")
        exec(self.src[start:end], ns)
        title, desc = ns["_club_page_seo_title_desc"]("Henley Midmar Yacht Club", "HMYC", {}, [], [])
        self.assertEqual(title, "Henley Midmar Yacht Club (HMYC) — results & events | SailingSA")
        self.assertIn("sailing club", desc.lower())
        placed, pdesc = ns["_club_page_seo_title_desc"](
            "Henley Midmar Yacht Club",
            "HMYC",
            {"address": "Midmar Dam, Howick, KwaZulu-Natal, 3290", "province": "KwaZulu-Natal"},
            [{"label": "Flying Fifteen"}],
            [{"display_title": "Flying Fifteen & Soling Nationals"}],
        )
        self.assertEqual(placed, "Henley Midmar Yacht Club – Sailing Club in Howick | SailingSA")
        self.assertIn("Howick", pdesc)
        self.assertIn("Flying Fifteen", pdesc)
        self.assertLessEqual(len(placed), 70)

    def test_roundup_hub_title_meta_og_h1_unchanged(self):
        bodies = [p.read_text(encoding="utf-8") for p in ROUNDUP_COPIES]
        self.assertEqual(bodies[0], bodies[1])
        html = bodies[0]
        self.assertIn("<title>SA Sailing News – Weekly Sailing Roundup | SailingSA</title>", html)
        self.assertIn('<meta property="og:title" content="SA Sailing News – Weekly Sailing Roundup | SailingSA">', html)
        self.assertIn("<h1>Weekly Roundup</h1>", html)
        self.assertIn("Weekly South African sailing news", html)

    def test_upsert_seo_head_leaves_h1(self):
        from typing import Optional

        ns = {
            "html_module": html_module,
            "re": re,
            "Optional": Optional,
            "_upsert_canonical_link": lambda html, href: html,
        }
        start = self.src.index("def _upsert_seo_head")
        end = self.src.index("_MARKETPLACE_SEO_TITLE =")
        exec(self.src[start:end], ns)
        src_html = (
            "<html><head><title>Old</title>"
            '<meta name="description" content="old desc">'
            '<meta property="og:title" content="Old">'
            '<meta property="og:description" content="old desc">'
            "</head><body><h1>Classifieds</h1></body></html>"
        )
        out = ns["_upsert_seo_head"](
            src_html,
            title="Boats & Sailing Gear for Sale in South Africa | SailingSA",
            description="Dinghies, Hobie, ILCA/Laser, Optimist and keelboats.",
        )
        self.assertIn("<h1>Classifieds</h1>", out)
        self.assertIn("<title>Boats &amp; Sailing Gear for Sale in South Africa | SailingSA</title>", out)
        self.assertIn('property="og:title"', out)
        self.assertIn('property="og:description"', out)

    def test_admin_auth_marker_untouched(self):
        self.assertIn('DEPLOY_MARKER = "2026-12-14-SIGNUP-CLAIM"', self.src)


if __name__ == "__main__":
    unittest.main()
