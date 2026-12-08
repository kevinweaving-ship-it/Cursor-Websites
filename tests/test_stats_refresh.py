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


def test_directory_html_snapshots_drop_when_results_change():
    inv = SRC[SRC.index("def _invalidate_public_stats_cache") : SRC.index("def _sailor_career_totals")]
    assert "sailingsa_classes_page.html" in inv
    assert "_CLASSES_PAGE_HTML_CACHE" in inv
    assert "_CLUB_PAGE_HTML_CACHE" in inv
    assert "_EVENTS_PAGE_HTML_CACHE" in inv
    assert "_REGATTA_WITH_COUNTS_CACHE" in inv
    classes = SRC[SRC.index("def _directory_classes_page") : SRC.index("def _directory_classes_page") + 1800]
    assert "disk_age" in classes


def test_member_results_expose_full_career_totals():
    assert "def _sailor_career_totals" in SRC
    assert '"total_races": tot_races' in SRC
    assert "r.raced, r.races_sailed" in SRC
    assert "total_races=_ssr_career.get(\"total_races\")" in SRC


def test_sailor_seo_leads_with_exact_career_counts():
    import seo_public_enhancements as seo

    _title, desc, extra = seo.sailor_seo_meta(
        "Sean Kavanagh",
        [
            {
                "regatta_id": "2026-12-05-hyc-club-racing",
                "event_name": "HYC Club Racing",
                "start_date": "2026-12-06",
                "club": "HYC",
                "class_canonical": "Ilca 6",
            }
        ],
        total_races=418,
        total_regattas=42,
    )
    assert desc.startswith("Sean Kavanagh: 418 races, 42 regattas")
    assert "400 races" not in desc
    assert extra["n_races"] == 418
    assert extra["n_regattas"] == 42


def test_stats_class_totals_count_races_per_event_not_per_boat():
    start = SRC.index("# Top 10 classes")
    chunk = SRC[start : start + 2800]
    assert "GROUP BY res.class_id, res.regatta_id" in chunk
    assert "races_this_event" in chunk
    assert "k ~ '^R[0-9]'" in chunk
    class_api = SRC[SRC.index("def api_class_by_id") : SRC.index("def api_class_by_id") + 9000]
    assert "GROUP BY res.regatta_id" in class_api
    assert "races_this_event" in class_api


def test_public_stats_cache_busts_when_results_change():
    assert '_PUBLIC_STATS_CACHE_KEY = "public_stats_full_v4"' in SRC
    assert "def _invalidate_public_stats_cache" in SRC
    assert "Updated as at" in SRC
    inv = SRC[SRC.index("def _invalidate_results_summary_cache_for_regatta") :]
    inv = inv[: inv.index("\ndef _normalize_result_status_patch")]
    assert "_invalidate_public_stats_cache()" in inv
    assert "ttl_seconds=30" in SRC[SRC.index("def _get_public_stats") : SRC.index("def _stats_page_html")]
