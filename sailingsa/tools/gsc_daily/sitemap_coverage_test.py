"""Sitemap coverage inspects real locs, not Page Indexing leftovers."""

from __future__ import annotations

import tempfile
from pathlib import Path

from sailingsa.tools.gsc_daily.sitemap_coverage import (
    _bucket,
    inspect_ui_url,
    phone_request_lines,
    render_lines,
    run,
    url_family,
)


def test_bucket():
    assert _bucket("Submitted and indexed") == "indexed"
    assert _bucket("URL is unknown to Google") == "unknown"
    assert _bucket("Discovered - currently not indexed") == "discovered"
    assert url_family("https://sailingsa.co.za/sailor/lara-dugas") == "sailor"
    assert url_family("https://sailingsa.co.za/sailing-roundup/issues/2026-11-23/") == "roundup"


def test_run_with_injected_inspect():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        locs = [
            "https://sailingsa.co.za/sailor/lara-dugas",
            "https://sailingsa.co.za/class/ilca-7",
            "https://sailingsa.co.za/sailing-roundup/issues/2026-11-23/",
        ]

        def inspect(url: str):
            if "2026-11-23" in url:
                return {
                    "indexStatusResult": {
                        "coverageState": "URL is unknown to Google",
                        "verdict": "NEUTRAL",
                    },
                    "inspectionResultLink": (
                        "https://search.google.com/search-console/inspect"
                        "?resource_id=sc-domain:sailingsa.co.za&id=TESTTOKEN"
                    ),
                }
            return {
                "indexStatusResult": {
                    "coverageState": "Submitted and indexed",
                    "verdict": "PASS",
                    "lastCrawlTime": "2026-11-29T00:00:00Z",
                }
            }

        out = run(token="x", root=root, budget=10, inspect=inspect, locs=locs)
        s = out["summary"]
        assert s["sitemap_urls"] == 3
        assert s["sampled"] == 3
        assert s["indexed"] == 2
        assert s["unknown"] == 1
        assert out["enqueued"] == 1
        lines = "\n".join(render_lines(out))
        assert "REAL SITEMAP" in lines
        assert "indexed 2" in lines
        phone = "\n".join(phone_request_lines(out))
        assert "Request indexing" in phone
        assert "2026-11-23" in phone
        assert "id=TESTTOKEN" in phone
        assert "id=https%3A" not in phone
        assert inspect_ui_url("https://sailingsa.co.za/foo").endswith("sailingsa.co.za")
        assert "id=TESTTOKEN" in inspect_ui_url(
            "https://search.google.com/search-console/inspect"
            "?resource_id=sc-domain:sailingsa.co.za&id=TESTTOKEN"
        )


if __name__ == "__main__":
    test_bucket()
    test_run_with_injected_inspect()
    print("ok")
