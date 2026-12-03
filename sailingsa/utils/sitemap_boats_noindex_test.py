"""Boat sitemap must match boat HTML robots: noindex when fewer than 2 results."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = (
    ROOT / "utils" / "sitemap_builder.py",
    ROOT / "sailingsa" / "utils" / "sitemap_builder.py",
)
WHERE = "(SELECT COUNT(*) FROM results r WHERE r.boat_id = b.boat_id) >= 2"


def test_boat_sitemap_threshold_matches_html_noindex():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        assert "BOAT_SITEMAP_MIN_RESULTS = 2" in text, path
        assert WHERE in text, path
        # If the live fetch function is present, it must not keep named 1-result boats.
        if "def _fetch_boats_with_results" in text:
            start = text.index("def _fetch_boats_with_results")
            chunk = text[start : start + 1800]
            assert WHERE in chunk, path
            assert "boat_names" not in chunk, path


if __name__ == "__main__":
    test_boat_sitemap_threshold_matches_html_noindex()
    print("ok")
