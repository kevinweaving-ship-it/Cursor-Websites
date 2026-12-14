"""2027 sailing calendar SSR: new no-slash URL, ItemList JSON-LD, no SportsEvent."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"


class SailingCalendar2027Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = API_PY.read_text(encoding="utf-8")

    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), (ROOT / "api" / "api.py").read_bytes())

    def test_route_is_no_slash_canonical(self):
        self.assertIn('@app.get("/sailing-calendar-2027", response_class=HTMLResponse)', self.src)
        self.assertNotIn('@app.get("/sailing-calendar-2027/")', self.src)
        self.assertIn("def _get_events_for_year", self.src)
        self.assertIn("def _sailing_calendar_year_page_html", self.src)
        cal = self.src.split("def _sailing_calendar_year_page_html", 1)[1]
        self.assertIn('href = "/regatta/"', cal)

    def test_title_and_events_shell(self):
        self.assertIn(
            '_CALENDAR_2027_SEO_TITLE = "South African Sailing Calendar 2027 – Regattas & Nationals | SailingSA"',
            self.src,
        )
        chunk = self.src.split("def _sailing_calendar_year_page_html", 1)[1].split("def sailing_calendar_2027_page", 1)[0]
        self.assertIn('id="events-dashboard"', chunk)
        self.assertIn('h1 class="section-title"', chunk)
        self.assertIn("_html_with_gold_header", chunk)
        self.assertNotIn("style=", chunk)

    def test_jsonld_itemlist_not_event(self):
        start = self.src.index("def _calendar_year_itemlist_jsonld")
        end = self.src.index("def _calendar_card_class_label")
        ns: dict = {}
        exec(self.src[start:end], ns)
        data = ns["_calendar_year_itemlist_jsonld"](
            2027,
            [{"regatta_id": "2027-01-lipton"}, {"regatta_id": "2027-01-lipton"}, {"regatta_id": ""}],
        )
        self.assertEqual(data["@type"], "ItemList")
        dumped = json.dumps(data)
        self.assertNotIn("SportsEvent", dumped)
        self.assertNotIn('"Event"', dumped)
        self.assertEqual(data["itemListElement"][0]["url"], "https://sailingsa.co.za/regatta/2027-01-lipton")
        self.assertEqual(len(data["itemListElement"]), 1)

    def test_no_visible_events_or_regattas_link_injection(self):
        events = self.src.split("def _events_page_html", 1)[1].split("def _events_dashboard_fragment", 1)[0]
        self.assertNotIn("sailing-calendar-2027", events)
        regattas = self.src.split("def _directory_regattas_page", 1)[1].split("def _directory_clubs_page", 1)[0]
        self.assertNotIn("sailing-calendar-2027", regattas)

    def test_admin_auth_marker_untouched(self):
        self.assertIn('DEPLOY_MARKER = "2026-12-14-SIGNUP-CLAIM"', self.src)


if __name__ == "__main__":
    unittest.main()
