""" /guides/ index must exist; existing guide slug URLs stay unchanged. """
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
GUIDES_INDEX = ROOT / "guides" / "index.html"
KNOWN = (
    "/guides/learn-to-sail-south-africa/",
    "/guides/sailing-in-the-overberg/",
    "/guides/south-african-sailing-results/",
    "/guides/junior-sailing-hermanus/",
)


class GuidesIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = API_PY.read_text(encoding="utf-8")

    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), (ROOT / "api" / "api.py").read_bytes())

    def test_guides_index_route_and_known_slugs(self):
        self.assertIn('@app.get("/guides/", response_class=HTMLResponse)', self.src)
        self.assertIn("def guides_index_page", self.src)
        self.assertIn("def _guides_index_entries", self.src)
        chunk = self.src.split("def _guides_index_entries", 1)[1].split("def events_type_page", 1)[0]
        self.assertIn('href="/guides/{html_module.escape(slug)}/"', chunk)
        for slug_url in KNOWN:
            slug = slug_url.strip("/").split("/")[-1]
            self.assertIn(f'"{slug}"', self.src)
            self.assertNotIn(f'href="/guides/{slug}"', chunk)

    def test_static_index_lists_existing_guides_only(self):
        html = GUIDES_INDEX.read_text(encoding="utf-8")
        self.assertIn("<title>Sailing Guides in South Africa | SailingSA</title>", html)
        self.assertIn('<link rel="canonical" href="https://sailingsa.co.za/guides/">', html)
        for url in KNOWN:
            self.assertIn(f'href="{url}"', html)
        self.assertNotIn('href="/guides/learn-to-sail-south-africa"', html)
        self.assertIn("<h1 class=\"section-title\">Sailing Guides</h1>", html)

    def test_nginx_exact_guides_index_proxy(self):
        nginx = (ROOT / "sailingsa" / "deploy" / "nginx-live-sites-enabled-sailingsa.conf").read_text(encoding="utf-8")
        self.assertIn("location = /guides/ {", nginx)
        self.assertIn("proxy_pass http://127.0.0.1:8000", nginx.split("location = /guides/ {", 1)[1][:400])

    def test_admin_auth_marker_untouched(self):
        self.assertIn('DEPLOY_MARKER = "2026-12-14-SIGNUP-CLAIM"', self.src)


if __name__ == "__main__":
    unittest.main()
