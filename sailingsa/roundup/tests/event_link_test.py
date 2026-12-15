"""Event ↔ Weekly Roundup URL mapping."""

from __future__ import annotations

import unittest

from sailingsa.roundup.event_link import (
    event_results_footer_html,
    event_roundup_anchor_html,
    public_roundup_href,
    roundup_fill_script,
    roundup_href_for_event,
)
from sailingsa.roundup.render import _awaiting_strip, _event_article


CARDS = {
    "issues": [
        {
            "issue_id": "2026-12-16",
            "html": "issues/2026-12-16/",
            "cards": [
                {
                    "id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
                    "url": "issues/2026-12-16/#2026-12-16-ldyc-sa-sailing-youth-national-championship",
                }
            ],
        },
        {
            "issue_id": "2026-12-14",
            "html": "issues/2026-12-14/",
            "cards": [
                {
                    "id": "2026-12-13-ldyc-mirror-nationals",
                    "url": "issues/2026-12-14/#2026-12-13-ldyc-mirror-nationals",
                }
            ],
        },
    ]
}


class EventRoundupLinkTests(unittest.TestCase):
    def test_newest_issue_wins(self):
        href = roundup_href_for_event("2026-12-13-ldyc-mirror-nationals", CARDS)
        self.assertEqual(
            href,
            "/sailing-roundup/issues/2026-12-14/#2026-12-13-ldyc-mirror-nationals",
        )

    def test_youth_nationals_maps(self):
        href = roundup_href_for_event(
            "2026-12-16-ldyc-sa-sailing-youth-national-championship", CARDS
        )
        self.assertEqual(
            href,
            "/sailing-roundup/issues/2026-12-16/#2026-12-16-ldyc-sa-sailing-youth-national-championship",
        )

    def test_unknown_event_has_no_url(self):
        self.assertEqual(roundup_href_for_event("no-such-event", CARDS), "")

    def test_absolute_card_url_becomes_path(self):
        href = public_roundup_href(
            "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/#abc",
            "2026-12-14",
            "abc",
        )
        self.assertEqual(href, "/sailing-roundup/issues/2026-12-14/#abc")

    def test_action_button_reuses_existing_class(self):
        html = event_roundup_anchor_html("2026-12-13-ldyc-mirror-nationals", CARDS)
        self.assertIn('class="action-button"', html)
        self.assertIn("Weekly Roundup", html)
        self.assertIn("/sailing-roundup/issues/2026-12-14/#2026-12-13-ldyc-mirror-nationals", html)
        self.assertNotIn("style=", html)

    def test_fill_script_skips_when_link_exists(self):
        js = roundup_fill_script("2026-12-13-ldyc-mirror-nationals")
        self.assertIn("data-roundup-event-link", js)
        self.assertIn("/sailing-roundup/cards.json", js)

    def test_roundup_story_has_event_results_at_bottom(self):
        sheet = {
            "event_id": "2026-12-13-ldyc-mirror-nationals",
            "name": "Mirror Nationals",
            "event_url": "/regatta/2026-12-13-ldyc-mirror-nationals",
            "copy": {
                "kicker": "REGATTA",
                "headline": "Mirror Nationals",
                "deck": "LDYC",
                "paras": ["Lead."],
            },
            "image": {},
            "fleets": [],
            "sources": [{"url": "/regatta/2026-12-13-ldyc-mirror-nationals", "label": "SailingSA results"}],
        }
        html = _event_article(sheet)
        self.assertIn("href='/regatta/2026-12-13-ldyc-mirror-nationals'", html)
        self.assertIn("Event results", html)
        self.assertGreater(
            html.rfind("Event results"),
            html.find("</header>"),
        )

    def test_awaiting_strip_links_event_page(self):
        sheet = {
            "event_id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
            "name": "Youth Nationals",
            "event_url": "/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship",
            "copy": {
                "kicker": "YN",
                "headline": "Youth Nationals",
                "deck": "Soon",
                "paras": ["Starts soon."],
            },
        }
        html = _awaiting_strip(sheet)
        self.assertIn("/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship", html)
        self.assertIn("Event page", html)

    def test_footer_omits_when_no_event_url(self):
        self.assertEqual(event_results_footer_html("Mirror", ""), "")


if __name__ == "__main__":
    unittest.main()
