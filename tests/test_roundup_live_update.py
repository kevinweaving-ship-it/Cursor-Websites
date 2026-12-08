from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sailingsa.roundup.live_update import (
    copy_is_substantial,
    copy_score,
    event_still_open,
    events_for_live_issue,
    fattest_issue,
    html_is_thinner,
    issue_mondays_now,
    live_window,
    merge_article,
    merge_media_dir,
    reporting_monday,
    results_table_html,
    upsert_live_results,
    would_thin_copy,
)

JHB = ZoneInfo("Africa/Johannesburg")


def test_hyc_weekend_reports_on_following_monday():
    assert reporting_monday(date(2026, 12, 5), date(2026, 12, 6)) == date(2026, 12, 7)


def test_sunday_only_event_uses_that_monday():
    assert reporting_monday(date(2026, 12, 6), date(2026, 12, 6)) == date(2026, 12, 7)


def test_midweek_event_uses_next_monday():
    assert reporting_monday(date(2026, 12, 2), date(2026, 12, 3)) == date(2026, 12, 7)


def test_thursday_opens_coming_monday_issue():
    mondays = issue_mondays_now(date(2026, 12, 3))
    assert date(2026, 11, 30) in mondays
    assert date(2026, 12, 7) in mondays


def test_tuesday_only_refreshes_last_monday():
    mondays = issue_mondays_now(date(2026, 12, 8))
    assert mondays == [date(2026, 12, 7)]


def test_open_while_racing_before_1830():
    now = datetime(2026, 12, 6, 17, 0, tzinfo=JHB)
    assert event_still_open(date(2026, 12, 5), date(2026, 12, 6), "Provisional", now)


def test_closed_after_1830_when_final():
    now = datetime(2026, 12, 6, 19, 0, tzinfo=JHB)
    assert not event_still_open(date(2026, 12, 5), date(2026, 12, 6), "Final", now)


def test_provisional_stays_open_through_monday():
    now = datetime(2026, 12, 7, 10, 0, tzinfo=JHB)
    assert event_still_open(date(2026, 12, 5), date(2026, 12, 6), "Provisional", now)


def test_provisional_keeps_updating_after_monday_until_final():
    now = datetime(2026, 12, 8, 12, 0, tzinfo=JHB)
    assert event_still_open(date(2026, 12, 5), date(2026, 12, 6), "Provisional", now)


def test_stops_14_days_after_event_even_if_still_provisional():
    now = datetime(2026, 12, 21, 12, 0, tzinfo=JHB)
    assert not event_still_open(date(2026, 12, 5), date(2026, 12, 6), "Provisional", now)


def test_friday_racing_reports_on_that_monday():
    assert reporting_monday(date(2026, 12, 4), date(2026, 12, 4)) == date(2026, 12, 7)


def test_live_window_is_thursday_to_sunday():
    assert live_window(date(2026, 12, 7)) == (date(2026, 12, 3), date(2026, 12, 6))


def test_saturday_event_is_on_coming_monday_issue():
    events = [
        {
            "event_name": "HYC Club Racing 2026",
            "start_date": "2026-12-05",
            "end_date": "2026-12-06",
            "regatta_id": "2026-12-05-hyc-club-racing",
        }
    ]
    found = events_for_live_issue(date(2026, 12, 7), events)
    assert found[0]["regatta_id"] == "2026-12-05-hyc-club-racing"


def _fat_article():
    return {
        "id": "2026-12-05-hyc-club-racing",
        "headline": "HYC Club Racing 2026: Sean Kavanagh, Martin Schultz and Ben Madel lead fleets at Hermanus",
        "deck": "HYC Club Racing @ Hermanus Yacht Club · 35 entries",
        "review_status": "rewritten",
        "ai_writer": "desk",
        "hero_image": {"url": "media/2026-12-05-hyc-club-racing-hero.jpg"},
        "blocks": [
            {
                "type": "paragraph",
                "text": (
                    "ILCA Club Champs, Carioca and Optimist sailed six races with one discard; "
                    "Sonnet, Hobie 16, Dabchick and LT sailed three. Sean Kavanagh won ILCA on 5 "
                    "with five firsts after discarding a third, eight points clear of Joshua Keytel."
                ),
            },
            {
                "type": "image",
                "url": "media/2026-12-05-hyc-synergy.jpg",
            },
        ],
        "sources": ["https://sailingsa.co.za/regatta/2026-12-05-hyc-club-racing"],
    }


def test_brief_rewrite_is_rejected_as_thin():
    fat = _fat_article()
    brief = {
        "headline": "HYC Club Racing 2026: provisional fleet leaders at Hermanus - HYC",
        "blocks": [
            {
                "type": "paragraph",
                "text": "Published fleet leaders: Carioca Schultz Single Handed: Martin Schultz.",
            }
        ],
        "hero_image": {"url": "media/2026-12-05-hyc-club-racing-hero.jpg"},
    }
    assert copy_is_substantial(fat)
    assert would_thin_copy(fat, brief)
    merged = merge_article(fat, brief, {"leaderboard": (["Fleet", "Winner"], [["ILCA", "Sean Kavanagh"]])})
    assert "Sean Kavanagh won ILCA" in merged["blocks"][0]["text"]
    assert merged["headline"].startswith("HYC Club Racing 2026: Sean Kavanagh")
    assert any(b.get("url") == "media/2026-12-05-hyc-synergy.jpg" for b in merged["blocks"])
    assert any(b.get("type") == "results" for b in merged["blocks"])


def test_new_photo_is_appended():
    fat = _fat_article()
    incoming = {
        "blocks": [
            {"type": "image", "url": "media/2026-12-06-mac-tsl-hero.jpg"},
        ]
    }
    merged = merge_article(fat, incoming, {})
    urls = [b.get("url") for b in merged["blocks"] if b.get("type") == "image"]
    assert "media/2026-12-05-hyc-synergy.jpg" in urls
    assert "media/2026-12-06-mac-tsl-hero.jpg" in urls


def test_html_guard_catches_138_to_7_link_collapse():
    old = "href=" * 138 + "x" * 300000
    new = "href=" * 7 + "x" * 1000
    assert html_is_thinner(old, new)


def test_media_dir_keeps_existing_and_adds_larger(tmp_path: Path):
    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / "hero.jpg").write_bytes(b"old")
    src = tmp_path / "src"
    src.mkdir()
    (src / "hero.jpg").write_bytes(b"new-larger-file")
    (src / "extra.jpg").write_bytes(b"extra")
    added = merge_media_dir(dest, src)
    assert "extra.jpg" in added
    assert (dest / "hero.jpg").read_bytes() == b"new-larger-file"
    assert (dest / "extra.jpg").exists()


def test_live_results_injected_without_dropping_desk_links():
    page = (
        "<article class='story' id='2026-12-05-hyc-club-racing'>"
        "<p><a href='/sailor/123'>Sean Kavanagh</a></p>"
        "<div class='board'><table><tr><td>old</td></tr></table></div>"
        "</article>"
    )
    table = results_table_html(
        {
            "slug": "2026-12-05-hyc-club-racing",
            "status": "Provisional",
            "leaderboard": (["Rank", "Helm"], [["1", "Sean Kavanagh"]]),
        }
    )
    out = upsert_live_results(page, "2026-12-05-hyc-club-racing", table)
    assert "/sailor/123" in out
    assert "old" in out
    assert "Live standings — Provisional" in out
    out2 = upsert_live_results(out, "2026-12-05-hyc-club-racing", table)
    assert out2.count("live-results-2026-12-05-hyc-club-racing") == 1


def test_fattest_issue_wins(tmp_path: Path):
    thin = tmp_path / "thin.json"
    fat = tmp_path / "fat.json"
    thin.write_text('{"articles":[{"blocks":[{"type":"paragraph","text":"hi"}]}]}')
    fat.write_text(
        '{"articles":[{"blocks":[{"type":"paragraph","text":"' + ("HYC copy " * 80) + '"}]}]}'
    )
    data, path = fattest_issue([thin, fat])
    assert path == fat
    assert copy_score(data) > copy_score({"articles": [{"blocks": [{"type": "paragraph", "text": "hi"}]}]})
