from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "api.py").read_text()


def test_stats_routes_are_no_store():
    assert 'return JSONResponse(_get_public_stats(), headers={"Cache-Control": "no-store"})' in SRC
    assert "HTMLResponse(_stats_page_html(data), headers={\"Cache-Control\": \"no-store\"})" in SRC


def test_public_stats_recent_requires_result_rows():
    start = SRC.index("# Last 10 events that have results")
    chunk = SRC[start : start + 900]
    assert "EXISTS (SELECT 1 FROM results r WHERE r.regatta_id = g.regatta_id)" in chunk
    assert "ORDER BY COALESCE(g.end_date, g.start_date) DESC" in chunk


def test_public_stats_cache_busts_when_results_change():
    assert '_PUBLIC_STATS_CACHE_KEY = "public_stats_full_v2"' in SRC
    assert "def _invalidate_public_stats_cache" in SRC
    assert "Updated as at" in SRC
    inv = SRC[SRC.index("def _invalidate_results_summary_cache_for_regatta") :]
    inv = inv[: inv.index("\ndef _normalize_result_status_patch")]
    assert "_invalidate_public_stats_cache()" in inv
    assert "ttl_seconds=30" in SRC[SRC.index("def _get_public_stats") : SRC.index("def _stats_page_html")]
