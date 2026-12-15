"""Close 13–21 special; dedicated Youth Nationals card with real poster."""

from __future__ import annotations

import unittest

from sailingsa.roundup.dec15_split import (
    YN_ID,
    close_mirror_feed_item,
    close_mirror_special,
    counts,
    patch_cards,
    patch_feed,
    returning_lines,
    youth_edition_html,
    youth_excerpt,
    youth_feed_item,
)


class Dec15SplitTests(unittest.TestCase):
    def test_counts(self):
        a_n, b_n = counts()
        self.assertEqual(a_n, 19)
        self.assertEqual(b_n, 15)

    def test_returning_podium_on_2026_list(self):
        a_ret, b_ret = returning_lines()
        self.assertEqual([p[0] for p in a_ret], ["Ben Henshilwood", "Bazolele Mseswa"])
        self.assertEqual(
            [p[0] for p in b_ret],
            ["Liam Geldenhuys", "Cameron Starke", "Sebastian Fourie"],
        )
        self.assertNotIn("Timothy Weaving", [p[0] for p in a_ret])

    def test_close_folio_and_drop_youth(self):
        html = (
            "<div class='folio'><span>SPECIAL · 13–21 DECEMBER 2026</span></div>"
            '<p class="deck">14 December 2026</p>'
            '<p class=\'lede\'>Ten races. The <a href="/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship">SA Sailing Youth National Championship</a> starts Wednesday 16 December at the same club.</p>'
            "<figcaption>Ziptrak Mirror Nationals — Day 2 on the water at Lake Deneys Yacht Club, 14 December 2026.</figcaption>"
            f'<article class="story story-classic event-story" id="{YN_ID}"><h2>Youth</h2></article>'
            '<article class="story" id="keep-me">Mirror</article>'
        )
        out = close_mirror_special(html)
        self.assertIn("WEEKLY ROUNDUP · 13–15 DECEMBER 2026", out)
        self.assertNotIn("SPECIAL · 13–21 DECEMBER 2026", out)
        self.assertIn("15 December 2026", out)
        self.assertIn("Windsail sid=572", out)
        self.assertNotIn(f'id="{YN_ID}"', out)
        self.assertIn('id="keep-me"', out)
        self.assertNotIn("Day 2 on the water", out)
        self.assertIn("Final as at 15 December 2026", out)

    def test_youth_copy_and_poster(self):
        item = youth_feed_item()
        excerpt = youth_excerpt()
        self.assertIn("19 Optimist A", excerpt)
        self.assertIn("15 Optimist B", excerpt)
        self.assertIn("starts soon", excerpt)
        self.assertIn("Ben Henshilwood", excerpt)
        self.assertIn("Liam Geldenhuys", excerpt)
        self.assertNotIn("Timothy Weaving", excerpt)
        self.assertTrue(item["image"].endswith("2026-sa-sailing-youth-nationals-poster.jpg"))
        self.assertNotIn("placeholder", item["image"].lower())
        html = youth_edition_html()
        self.assertIn("SPECIAL · 16–21 DECEMBER 2026", html)
        self.assertIn("2026-sa-sailing-youth-nationals-poster.jpg", html)
        self.assertIn("19 Optimist A", html)
        self.assertIn("WhatsApp", html)
        self.assertIn("Windsail", html)

    def test_feed_and_cards_order(self):
        feed = [
            {
                "headline": "Mirror",
                "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
                "excerpt": "Ten races. Youth Nationals opens Wednesday 16 December at Lake Deneys.",
            },
            {"headline": "HYC", "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-07/"},
        ]
        out = patch_feed(feed)
        self.assertIn("win the 2026 Mirror Nationals after Day 3", out[0]["headline"])
        self.assertEqual(out[0]["image_caption"], "Ziptrak Mirror Nationals at Lake Deneys Yacht Club.")
        self.assertNotIn("Day 2", out[0]["image_caption"])
        self.assertTrue(out[1]["url"].endswith("/2026-12-16/"))
        self.assertEqual(out[1]["hero_after"], "2026-12-16T00:01:00+02:00")
        self.assertNotIn("Youth Nationals opens", out[0]["excerpt"])
        cards = patch_cards(
            {
                "issues": [
                    {
                        "issue_id": "2026-12-14",
                        "html": "issues/2026-12-14/",
                        "cards": [
                            {"id": "mirror", "headline": "Mirror"},
                            {"id": YN_ID, "headline": "Youth"},
                        ],
                    }
                ]
            }
        )
        self.assertEqual(cards["issues"][0]["issue_id"], "2026-12-16")
        ids = [c["id"] for c in cards["issues"][1]["cards"]]
        self.assertNotIn(YN_ID, ids)
        self.assertIn("mirror", ids)

    def test_close_feed_is_final_day_3(self):
        item = close_mirror_feed_item(
            {
                "headline": "Grant Ekermans and Shamier Abrahams leads the 2026 Mirror Nationals after Day 3",
                "excerpt": "Ten races. Youth Nationals opens Wednesday 16 December at Lake Deneys.",
                "image_caption": "Ziptrak Mirror Nationals — Day 2 on the water at Lake Deneys Yacht Club, 14 December 2026.",
                "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
            }
        )
        self.assertIn("win the 2026 Mirror Nationals after Day 3", item["headline"])
        self.assertIn("Day 3 of 3", item["excerpt"])
        self.assertIn("10 races", item["excerpt"])
        self.assertIn("Final", item["excerpt"])
        self.assertNotIn("Day 2", item["image_caption"])
        self.assertNotIn("14 December", item["image_caption"])


if __name__ == "__main__":
    unittest.main()
