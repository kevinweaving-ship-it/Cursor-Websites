"""Roundup JSON-LD about/mentions items must not be Event."""
from __future__ import annotations

import json
import unittest

from utils.roundup_jsonld import demote_about_mentions_events, rewrite_roundup_html


SAMPLE = """<html><head>
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "NewsArticle", "headline": "Weekly Roundup", "about": [{"@type": "SportsEvent", "name": "Mykonos Offshore", "sport": "Sailing", "url": "https://sailingsa.co.za/regatta/x"}], "mentions": {"@type": "Event", "name": "Headline only"}}</script>
</head><body><h2>Mykonos Offshore</h2></body></html>"""


class RoundupJsonLdTests(unittest.TestCase):
    def test_demote_about_and_mentions_only(self):
        src = {
            "@type": "NewsArticle",
            "about": [{"@type": "SportsEvent", "name": "A", "url": "/regatta/a"}],
            "author": {"@type": "Organization", "name": "SailingSA"},
        }
        out = demote_about_mentions_events(src)
        self.assertEqual(out["@type"], "NewsArticle")
        self.assertEqual(out["about"][0]["@type"], "Thing")
        self.assertEqual(out["about"][0]["name"], "A")
        self.assertEqual(out["author"]["@type"], "Organization")

    def test_rewrite_html_keeps_visible_copy(self):
        html = rewrite_roundup_html(SAMPLE)
        self.assertIn("<h2>Mykonos Offshore</h2>", html)
        match = html.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0]
        data = json.loads(match)
        self.assertEqual(data["@type"], "NewsArticle")
        self.assertEqual(data["about"][0]["@type"], "Thing")
        self.assertEqual(data["mentions"]["@type"], "Thing")
        self.assertNotIn("SportsEvent", html)
        self.assertNotIn('"@type": "Event"', match)


if __name__ == "__main__":
    unittest.main()
