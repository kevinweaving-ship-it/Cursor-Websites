"""robots.txt: keep Disallow /api/, allow public read endpoints Google needs."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_API_ALLOWS = (
    "Allow: /api/member/*/results",
    "Allow: /api/class/",
)


def _robots_paths() -> list[Path]:
    return [
        ROOT / "robots.txt",
        ROOT / "sailingsa" / "frontend" / "robots.txt",
    ]


class RobotsPublicApiAllowTests(unittest.TestCase):
    def test_static_robots_keep_api_disallow_and_add_public_allows(self):
        for path in _robots_paths():
            text = path.read_text(encoding="utf-8")
            self.assertIn("Disallow: /api/", text, path)
            for line in PUBLIC_API_ALLOWS:
                self.assertIn(line, text, path)
            self.assertNotIn("Allow: /api/standings/db", text, path)
            self.assertIn("Allow: /api/og/", text, path)
            self.assertIn("Allow: /api/club-logo/", text, path)
            self.assertIn("Sitemap: https://sailingsa.co.za/sitemap.xml", text, path)
            allow_member = text.index("Allow: /api/member/*/results")
            allow_class = text.index("Allow: /api/class/")
            disallow_api = text.index("Disallow: /api/")
            self.assertLess(allow_member, disallow_api, path)
            self.assertLess(allow_class, disallow_api, path)

    def test_api_py_robots_route_matches_static_allows(self):
        for rel in ("api.py", "api/api.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn('"Allow: /api/member/*/results\\n"', src, rel)
            self.assertIn('"Allow: /api/class/\\n"', src, rel)
            self.assertIn('"Disallow: /api/\\n"', src, rel)
            self.assertNotIn("/api/standings/db", src.split("def serve_robots_txt()", 1)[1].split("@app.", 1)[0])

    def test_api_py_duplicates_stay_identical(self):
        a = (ROOT / "api.py").read_bytes()
        b = (ROOT / "api" / "api.py").read_bytes()
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
