#!/usr/bin/env python3
"""Sitemap sailor locs must be the live /sailor/{slug} 200 canonical, never aliases."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.sitemap_builder import (  # noqa: E402
    _sas_personal_display_name,
    _slug_from_name,
    _sailor_canonical_slug,
    _is_reserved_public_slug,
)


class SailorCanonicalSitemapTests(unittest.TestCase):
    def test_comma_flip_matches_live_route(self):
        display = _sas_personal_display_name("", "", "Giovannini, Max")
        self.assertEqual(display, "Max Giovannini")
        slug = _sailor_canonical_slug(display)
        self.assertEqual(slug, "max-giovannini")
        self.assertNotEqual(_slug_from_name("Giovannini, Max"), "giovannini-max")
        self.assertEqual(_slug_from_name("Giovannini, Max"), "max-giovannini")

    def test_first_last_columns_win(self):
        display = _sas_personal_display_name("Max", "Giovannini", "Giovannini, Max")
        self.assertEqual(display, "Max Giovannini")
        self.assertEqual(_sailor_canonical_slug(display), "max-giovannini")

    def test_already_first_last_unchanged(self):
        self.assertEqual(_slug_from_name("Ethan Kruger"), "ethan-kruger")
        self.assertEqual(
            _sas_personal_display_name("Hayden", "Miller", "Hayden Miller"),
            "Hayden Miller",
        )

    def test_sitemap_loc_is_path_not_alias(self):
        slug = _sailor_canonical_slug(
            _sas_personal_display_name("Max", "Giovannini", "Giovannini, Max")
        )
        loc = f"/sailor/{slug}"
        self.assertEqual(loc, "/sailor/max-giovannini")
        self.assertNotEqual(loc, "/sailor/giovannini-max")

    def test_reserved_names_not_indexable_slugs(self):
        self.assertTrue(_is_reserved_public_slug("unknown"))
        self.assertTrue(_is_reserved_public_slug("tbd"))
        self.assertFalse(_is_reserved_public_slug("max-giovannini"))


if __name__ == "__main__":
    unittest.main()
