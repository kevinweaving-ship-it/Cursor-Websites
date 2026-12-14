from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-12-30-hyc-sonnet-nationals"


def _sonnet_block():
    src = (ROOT / "api.py").read_text()
    start = src.index(f'elif str(regatta_id) == "{RID}":')
    end = src.index("elif ", start + 1)
    return src[start:end]


def test_api_injects_hyc_cam_not_empty_leaderboard():
    block = _sonnet_block()
    assert "live-cam-sources.js?v=clubwx23" in block
    assert "midmar-live-media.js?v=sonnet4" in block
    assert "club-live-media.js?v=wxlive7" in block
    assert "midmar-leaderboard.js?v=hycsonnet1" in block
    assert "midmar-media-rotate.js" not in block
    helper = (ROOT / "api.py").read_text().split("def _hyc_sonnet_live_cards_html")[1].split("def ")[0]
    assert "midmar-leaderboard" not in helper
    assert 'data-venue-club="hyc"' in helper


def test_live_media_uses_club_cam_on_sonnet_nats():
    src = (ROOT / "js/midmar-live-media.js").read_text()
    assert "function isSonnetNats()" in src
    assert "function isHycVenue()" in src
    assert RID in src
    assert "if (isHycVenue())" in src
    assert 'host.setAttribute("data-venue-club", "hyc")' in src
    assert "if (!isHycVenue())" in src
    assert "if (!isHycVenue()) loadScript(\"/js/midmar-media-rotate.js?v=mmrot4\")" in src


def test_leaderboard_hides_until_race_scores():
    src = (ROOT / "js/midmar-leaderboard.js").read_text()
    assert "function setBoardVisible(host, on)" in src
    assert "setBoardVisible(host, false)" in src
    assert "setBoardVisible(host, true)" in src
    assert "if (!card.hasAttribute('data-mm-lb-ready')) card.setAttribute('hidden', '');" in src
    assert "#midmar-lb-host[hidden],.midmar-lb[hidden]{display:none!important}" in src
    assert "midmar-leaderboard-css-v14" in src
    assert "Waiting for race scores" not in src.split("function setBoardVisible")[1].split("function load")[0]


def test_club_live_media_sa_toggle_applies_on_event_host():
    src = (ROOT / "js/club-live-media.js").read_text()
    assert ".regatta-page .midmar-live-media[data-venue-club]" in src
    assert "Show live cam to public" in src
    assert "/api/super-admin/club-cam/hyc" in src
