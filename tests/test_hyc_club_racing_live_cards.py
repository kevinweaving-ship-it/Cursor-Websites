from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-12-05-hyc-club-racing"


def test_api_injects_hyc_club_racing_std_cards():
    src = (ROOT / "api.py").read_text()
    assert f'elif str(regatta_id) == "{RID}":' in src
    assert "midmar-live-media.js?v=hycclub2" in src
    assert "midmar-leaderboard.js?v=hycclub2" in src
    assert "midmar-media-rotate.js?v=mmrot4" in src


def test_live_media_treats_club_racing_as_hyc_venue():
    src = (ROOT / "js/midmar-live-media.js").read_text()
    assert "function isHycClubRacing()" in src
    assert "function isHycVenue()" in src
    assert RID in src
    assert "/artwork/Event%20Logo/HYC-Club-Racing.png" in src
    assert "pws-iovers2" in src


def test_leaderboard_keeps_all_club_racing_fleets():
    src = (ROOT / "js/midmar-leaderboard.js").read_text()
    assert RID in src
    assert "HYC_CLUB_FLEET_ORDER" in src
    assert "var groups = isHycClubRacing()" in src
    for slug in ("carioca", "optimist", "ilca-club-champs", "sonnet", "lt-windsurfer", "dabchick"):
        assert slug in src


def test_reels_card_polls_club_racing_event_feed():
    src = (ROOT / "js/mm-lipton-reels-card.js").read_text()
    assert RID in src
    assert "function isHycClubRacing()" in src
