"""Live Event Special stays current; HYC weekly is previous; YN later becomes hero."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

from sailingsa.deploy.sailing_roundup_app_import import live_event_edition as lee

JHB = ZoneInfo("Africa/Johannesburg")
ROOT = Path(__file__).resolve().parents[1]


def test_issue_json_is_live_event_not_weekly():
    data = (ROOT / "sailing-roundup/issues/2026-12-14/issue.json").read_text()
    assert '"title": "Live Event"' in data
    assert '"edition_label": "Special"' in data
    assert "2026-12-13-ldyc-mirror-nationals" in data
    assert "2026-12-16-ldyc-sa-sailing-youth-national-championship" in data
    assert "Hayden Miller" not in data
    assert "HYC Club Racing" not in data


def test_is_live_event_edition():
    assert lee.is_live_event_edition({"title": "Live Event", "edition_label": "Special"})
    assert not lee.is_live_event_edition({"title": "Weekly Roundup", "edition_date": "2026-12-07"})


def test_allowed_slugs_are_mirror_and_youth_only():
    data = {"articles": [{"id": lee.MIRROR_SLUG}, {"id": lee.YOUTH_SLUG}]}
    assert lee.allowed_live_event_slug(lee.MIRROR_SLUG, data)
    assert lee.allowed_live_event_slug(lee.YOUTH_SLUG, data)
    assert not lee.allowed_live_event_slug("2026-12-05-hyc-club-racing", data)
    assert not lee.allowed_live_event_slug("2026-12-12-hbyc-leopard-challenge-leg-4", data)
    polluted = {"articles": [{"id": "2026-12-09-hmyc-ussa-sailing-championships"}]}
    assert not lee.allowed_live_event_slug("2026-12-09-hmyc-ussa-sailing-championships", polluted)


def test_ended_mirror_drops_below_live_youth():
    now = dt.datetime(2026, 12, 16, 12, 0, tzinfo=JHB)
    articles = [
        {"type": "feature", "id": "lead"},
        {
            "type": "regatta_report",
            "id": lee.MIRROR_SLUG,
            "end_date": "2026-12-15",
            "entries": 26,
            "hero_image": {"url": "mirror.jpg"},
        },
        {
            "type": "regatta_report",
            "id": lee.YOUTH_SLUG,
            "end_date": "2026-12-21",
            "start_date": "2026-12-16",
            "entries": 80,
            "hero_image": {"url": "youth.jpg"},
        },
    ]
    out = lee.sort_live_event_articles(articles, now)
    assert out[0]["id"] == "lead"
    assert out[1]["id"] == lee.YOUTH_SLUG
    assert out[2]["id"] == lee.MIRROR_SLUG
    data = lee.apply_hero_from_lead_report({"articles": out})
    assert data["articles"][0]["hero_image"]["url"] == "youth.jpg"


def test_stamp_update_date_is_today_not_monday():
    data = {
        "title": "Live Event",
        "edition_label": "Special",
        "articles": [{"type": "feature", "deck": "old"}],
    }
    out = lee.stamp_update_date(data, dt.date(2026, 12, 13))
    assert out["updated_at"] == "2026-12-13"
    assert out["articles"][0]["deck"] == "13 December 2026"


def test_results_headline_not_event_name_list():
    data = {
        "title": "Live Event",
        "edition_label": "Special",
        "articles": [
            {
                "type": "feature",
                "editorial_headline": "Mirror Nationals, SA Sailing Youth Nationals",
            },
            {
                "type": "regatta_report",
                "id": lee.MIRROR_SLUG,
                "headline": "Ziptrak Mirror Nationals: Grant Ekermans leads after three races at Lake Deneys",
                "result_status": "Provisional - Day 1 of 3",
                "end_date": "2026-12-15",
                "hero_image": {"url": "mirror.jpg"},
                "week_fact": {
                    "title": "Ziptrak Mirror Nationals",
                    "winner": "Grant Ekermans",
                    "slug": lee.MIRROR_SLUG,
                    "status": "Provisional - Day 1 of 3",
                },
            },
            {
                "type": "regatta_report",
                "id": lee.YOUTH_SLUG,
                "headline": "SA Sailing Youth National Championship starts Wednesday",
                "end_date": "2026-12-21",
            },
        ],
    }
    out = lee.apply_hero_from_lead_report(data)
    headline = lee.results_editorial_headline(out)
    assert "Grant Ekermans" in headline
    assert "Day 1" in headline
    assert "SA Sailing Youth" not in headline
    html = lee.edition_headline_html(out)
    assert "/sailor/grant-ekermans" in html
    assert "after Day 1" in html


def test_feed_fields_keep_special_not_weekly():
    fields = lee.feed_fields_for_live_event(
        {
            "title": "Live Event",
            "edition_label": "Special",
            "updated_at": "2026-12-13",
            "articles": [{"type": "feature", "editorial_headline": "Mirror Nationals, SA Sailing Youth Nationals"}],
        },
        "2026-12-14",
    )
    assert fields["series"] == "Live Event"
    assert fields["edition_label"] == "Special"
    assert fields["published_at"] == "2026-12-13"
    assert "Weekly" not in fields["title"]
