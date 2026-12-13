"""Live roundup injector must not duplicate a class board or empty table."""
from sailingsa.deploy.sailing_roundup_app_import import load

lu = load("live_update")


def test_article_from_event_meta_is_sailing_copy_only():
    ev = {
        "regatta_id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
        "event_name": "SA Sailing Youth National Championship",
        "start_date": "2026-12-16",
        "end_date": "2026-12-21",
        "club_name": "Lake Deneys Yacht Club",
        "host_club_slug": "ldyc",
    }
    art = lu.article_from_event_meta("2026-12-14", ev)
    text = " ".join(b.get("text") or "" for b in art.get("blocks") or [])
    assert "starts at Lake Deneys Yacht Club" in text
    assert "does not invent" not in text
    assert "event URL" not in text
    assert "waiting for Monday" not in text
    assert "expands in place" not in text


def test_empty_leaderboard_is_not_html():
    html = lu.results_table_html(
        {
            "slug": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
            "status": "Final",
            "leaderboard": [
                ["Pos", "Helm", "Crew", "Club", "Sail No", "Nett"],
                [["", "", "", "", "", ""]],
            ],
        }
    )
    assert html == ""


def test_upsert_skips_when_class_board_already_exists():
    page = (
        "<article id='2026-12-13-ldyc-mirror-nationals'>"
        "<h3 class='board-label'>Mirror · 26 entries</h3>"
        "<div class='board'><table><tr><td>1st</td></tr></table></div>"
        "</article>"
    )
    injected = lu.results_table_html(
        {
            "slug": "2026-12-13-ldyc-mirror-nationals",
            "title": "Mirror",
            "entries": 26,
            "status": "Provisional - Day 1 of 3",
            "leaderboard": [
                ["Pos", "Helm"],
                [["1", "Grant Ekermans"]],
            ],
        }
    )
    assert injected
    out = lu.upsert_live_results(page, "2026-12-13-ldyc-mirror-nationals", injected)
    assert out == page
    assert out.count("<div class='board'") == 1
    assert "Live standings" not in out
