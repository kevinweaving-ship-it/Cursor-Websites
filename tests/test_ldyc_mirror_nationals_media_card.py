from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-12-13-ldyc-mirror-nationals"


def _mirror_block():
    src = (ROOT / "api.py").read_text()
    start = src.index(f'elif str(regatta_id) == "{RID}":')
    end = src.index("elif ", start + 1)
    return src[start:end]


def test_api_injects_mirror_nats_media_card():
    block = _mirror_block()
    assert "midmar-live-media.js?v=mirrormm1" in block
    assert "midmar-leaderboard.js?v=mmlb28mirror" in block
    assert 'id="midmar-leaderboard"' in block
    assert "club-live-media.js" not in block
    assert "live-cam-sources.js" not in block
    assert "midmar-media-rotate.js" not in block


def test_live_media_treats_mirror_nats_as_event_reels():
    src = (ROOT / "js/midmar-live-media.js").read_text()
    assert "function isMirrorNats()" in src
    assert RID in src
    assert "isMirrorNats()" in src
    assert "/artwork/Class%20Logo/Mirror-Class-Logo.png" in src
    assert 'var sa = isHycClubRacing() || isMirrorNats() ? null : makeSaCard();' in src
    assert f'data-regatta-id="{RID}"] .mm-lipton-reels-thumb img' in src


def test_reels_card_polls_mirror_mm_clips():
    src = (ROOT / "js/mm-lipton-reels-card.js").read_text()
    assert "function isMirrorNats()" in src
    assert RID in src
    assert "var mirrorNats = rid === '2026-12-13-ldyc-mirror-nationals';" in src
    assert "|| mirrorNats)" in src
    assert "isHycClubRacing() || isMirrorNats()" in src
