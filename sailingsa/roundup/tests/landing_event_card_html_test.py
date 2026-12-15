"""Youth Nationals extra </div> must not close the landing container."""

from __future__ import annotations

import unittest

from sailingsa.roundup.landing_cards import repair_landing_event_card_html

YN = (
    '<article class="sa-home-regatta-card landing-event-card landing-event-card--upcoming"'
    ' data-landing-event-slot="1" data-event-id="46">'
    '<div class="sa-home-regatta-top">'
    '<div class="sa-home-regatta-actions">'
    '<a class="sa-home-regatta-btn sa-home-regatta-btn--upcoming">Upcoming event</a>'
    "</div></div></div>"
    '<a class="landing-event-card-hit" href="/regatta/yn"></a></article>'
)

CAPE = (
    '<article class="sa-home-regatta-card landing-event-card landing-event-card--upcoming"'
    ' data-landing-event-slot="2">'
    '<div class="sa-home-regatta-top">'
    '<div class="sa-home-regatta-actions">'
    '<a class="sa-home-regatta-btn sa-home-regatta-btn--upcoming">Upcoming event</a>'
    "</div></div>"
    '<a class="landing-event-card-hit" href="/regatta/cape-31"></a></article>'
)


class LandingEventCardHtmlTests(unittest.TestCase):
    def test_strips_unmatched_close_before_hit(self):
        out = repair_landing_event_card_html(YN)
        self.assertNotIn("</div></div></div><a class=\"landing-event-card-hit\"", out)
        self.assertIn("</div></div><a class=\"landing-event-card-hit\"", out)
        self.assertEqual(out.count("<div"), out.count("</div"))

    def test_leaves_balanced_cards_alone(self):
        self.assertEqual(repair_landing_event_card_html(CAPE), CAPE)

    def test_js_rehomes_stray_cards(self):
        from pathlib import Path

        js = (Path(__file__).resolve().parents[3] / "js/landing-event-entries.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("function rehomeStrayCards", js)
        self.assertIn("temp-landing-hero-image", js)
