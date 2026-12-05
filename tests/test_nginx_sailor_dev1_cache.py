"""Guard sailor /dev-1 /regatta nginx entity-cache snippet."""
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
        sailor = self.text.split("location ~ ^/sailor/", 1)[1].split("location ~ ^/regatta/", 1)[0]
        self.assertIn("proxy_cache ssa_entity;", sailor)
        self.assertNotIn("proxy_cache off;", sailor)
        self.assertNotIn("private, no-store", sailor)

    def test_regatta_slug_is_cached_not_sheets(self) -> None:
        block = self.text.split("location ~ ^/regatta/[^/]+/?$", 1)[1].split("location = /dev-1", 1)[0]
        self.assertIn("proxy_cache ssa_entity;", block)
        self.assertIn("proxy_cache_valid 200 60s;", block)
        self.assertIn("[^/]+/?$", self.text)

    def test_dev1_caches_when_sas_id_present(self) -> None:
        dev1 = self.text.split("location = /dev-1", 1)[1]
        self.assertIn("proxy_cache ssa_entity;", dev1)
        self.assertIn("if ($arg_sas_id != \"\") { set $dev1_bypass 0; }", dev1)
        self.assertNotIn("proxy_cache_bypass $cookie_session;", dev1)


if __name__ == "__main__":
    unittest.main()
