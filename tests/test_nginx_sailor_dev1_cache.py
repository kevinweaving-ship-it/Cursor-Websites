"""Guard the sailor + /dev-1 nginx entity-cache snippet.

Live applied this on 2026-12-05 so crawler storms and hub-search /dev-1
embeds do not pin the 4 API workers. Do not ship proxy_cache off on /sailor/.
"""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNIPPET = ROOT / "sailingsa" / "deploy" / "nginx-sailor-dev1-entity-cache.conf"


class NginxSailorDev1CacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SNIPPET.read_text(encoding="utf-8")

    def test_snippet_exists(self) -> None:
        self.assertTrue(SNIPPET.is_file())

    def test_sailor_uses_entity_cache_not_off(self) -> None:
        sailor = self.text.split("location ~ ^/sailor/", 1)[1].split("location = /dev-1", 1)[0]
        self.assertIn("proxy_cache ssa_entity;", sailor)
        self.assertNotIn("proxy_cache off;", sailor)
        self.assertNotIn("private, no-store", sailor)

    def test_dev1_uses_entity_cache_and_bypasses_session_cookie(self) -> None:
        dev1 = self.text.split("location = /dev-1", 1)[1]
        self.assertIn("proxy_cache ssa_entity;", dev1)
        self.assertIn("proxy_cache_bypass $cookie_session;", dev1)
        self.assertIn("proxy_no_cache $cookie_session;", dev1)
        self.assertIn("proxy_cache_valid 200 5m;", dev1)


if __name__ == "__main__":
    unittest.main()
