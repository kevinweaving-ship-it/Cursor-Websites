"""2026-12-16 must use the weekly roundup template, not a SPECIAL poster page."""
from pathlib import Path

HTML = Path(__file__).resolve().parents[1] / "sailing-roundup/issues/2026-12-16/index.html"


def test_2026_12_16_is_std_weekly_roundup():
    t = HTML.read_text(encoding="utf-8")
    assert "<title>Weekly Roundup — 2026-12-16</title>" in t
    assert 'class="weekly-roundup-edition"' in t
    assert "WEDNESDAY 16 DECEMBER 2026" in t
    assert "Weekly Roundup" in t
    assert 'class="roundup-edition-no"' in t
    assert t.count("event-story") >= 3
    assert "hero-support" in t
    assert "34 entries" in t
    assert "SPECIAL" not in t
    assert "hero-poster" not in t
    assert "fonts.googleapis.com" not in t
    assert "Optimist A · 19" not in t
    assert 'id="roundup-edition-no"' in t or ".roundup-edition-no{" in t
