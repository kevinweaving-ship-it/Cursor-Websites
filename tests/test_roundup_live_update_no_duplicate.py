"""Live roundup injector must not duplicate a class board or empty table."""
from pathlib import Path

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


DAY1 = (
    "<title>2026 Mirror Nationals Day 1 Results (13 Dec 2026)</title>"
    '<a href="/sailor/grant-ekermans">Grant Ekermans</a>'
    '<a href="/sailor/mark-hawksworth">Mark Hawksworth</a>'
    '<a href="/sailor/luke-liebrecht">Luke Liebrecht</a>'
    + ("x" * 90_000)
)
WEEKLY = "<title>Weekly Roundup — 2026-12-14</title><h1>Weekly Roundup</h1>" + ("y" * 80_000)


def test_existing_day1_html_is_never_replaced():
    assert lu.edition_html_is_kept(DAY1)
    assert not lu.incoming_html_may_replace(DAY1, WEEKLY)
    assert lu.html_is_thinner(DAY1, WEEKLY)


def test_restore_missing_media_from_last_good(tmp_path: Path):
    www = tmp_path / "www"
    issue = www / "issues" / "2026-12-14"
    good = www / ".last-good" / "issues" / "2026-12-14" / "media"
    good.mkdir(parents=True)
    (good / "hero.jpg").write_bytes(b"photo")
    issue.mkdir(parents=True)
    assert lu.restore_missing_media(issue, www) == 1
    assert (issue / "media" / "hero.jpg").read_bytes() == b"photo"
    assert lu.restore_missing_media(issue, www) == 0


def test_public_excerpt_drops_laundry():
    raw = (
        "This Special Live Event edition covers more than a week: the Ziptrak Mirror Nationals. "
        "After three races with no discard, Grant Ekermans on Soul Surfer leads the 26-boat Mirror fleet on 4 points."
    )
    out = lu.public_excerpt(raw)
    assert "covers more than a week" not in out
    assert "Grant Ekermans" in out


def test_patch_edition_headline_html_only_replaces_h2():
    page = (
        "<h1>Mirror Nationals Day 1 Results</h1>"
        '<h2 class="edition-headline">Mirror Nationals and SA Sailing Youth Nationals</h2>'
        "<p class='lede'>Grant Ekermans leads.</p>"
    )
    inner = '<a href="/sailor/grant-ekermans">Grant Ekermans</a> leads the 2026 Mirror Nationals after Day 1'
    out = lu.patch_edition_headline_html(page, inner)
    assert inner in out
    assert "SA Sailing Youth Nationals" not in out
    assert "<h1>Mirror Nationals Day 1 Results</h1>" in out
    assert "Grant Ekermans leads." in out


def test_sync_issue_dir_keeps_existing_html(tmp_path: Path):
    src = tmp_path / "stage"
    dest = tmp_path / "live"
    src.mkdir()
    dest.mkdir()
    (src / "index.html").write_text(WEEKLY)
    (dest / "index.html").write_text(DAY1)
    (src / "issue.json").write_text('{"title": "Weekly Roundup", "status": "draft"}')
    (dest / "issue.json").write_text(
        '{"title": "Live Event", "edition_label": "Special", "status": "live"}'
    )
    (src / "photo.jpg").write_bytes(b"new")
    (src / "media").mkdir()
    (src / "media" / "extra.jpg").write_bytes(b"extra-photo")
    lu.sync_issue_dir(src, dest)
    assert (dest / "index.html").read_text() == DAY1
    assert "Live Event" in (dest / "issue.json").read_text()
    assert (dest / "media" / "extra.jpg").read_bytes() == b"extra-photo"
