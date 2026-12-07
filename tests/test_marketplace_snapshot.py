from pathlib import Path
import datetime as dt
from zoneinfo import ZoneInfo
import re

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "sailingsa/deploy/marketplace/marketplace_refresh.py").read_text()


def test_refresh_stamps_snapshot_to_refresh_day():
    assert "def stamp_snapshot" in SRC
    assert "SNAPSHOT_META" in SRC
    assert "carfind" in SRC
    assert "www.carfind.co.za" in SRC
    assert "if publish:" in SRC
    assert "full_html = stamp_snapshot(full_html, final, when)" in SRC
    assert "def junkmail_photo_urls" in SRC
    assert "def junkmail_listing_fields" in SRC
    assert "junkmailimages.blob.core.windows.net/large/" in SRC
    assert 'p.add_argument("--only"' in SRC
    assert "junkmail skip" in SRC
    browser = (ROOT / "sailingsa/deploy/marketplace/junkmail_browser.js").read_text()
    assert "function freeDisplay" in browser
    assert "/tmp/.X11-unix/X" in browser


def test_stamp_snapshot_rewrites_november_banner():
    html = (
        '<p class="mp-meta">Snapshot as of 17 November 2026 (Africa/Johannesburg). '
        "256 listings collected; probable duplicates are hidden unless you choose to show them. "
        "Built 2026-11-17T13:19:56+02:00.</p>"
    )
    meta = next(line for line in SRC.splitlines() if line.startswith("SNAPSHOT_META"))
    start = SRC.index("def stamp_snapshot")
    end = SRC.index("\ndef unwanted(")
    ns = {"re": re, "ZoneInfo": ZoneInfo, "dt": dt}
    exec(meta + "\n" + SRC[start:end], ns)
    out = ns["stamp_snapshot"](
        html,
        [{"id": i} for i in range(268)],
        dt.datetime(2026, 12, 7, 19, 49, 5, tzinfo=ZoneInfo("Africa/Johannesburg")),
    )
    assert "Snapshot as of 7 December 2026" in out
    assert "268 listings collected" in out
    assert "Built 2026-12-07T19:49:05+02:00" in out
    assert "17 November" not in out


def test_unwanted_rejects_carfind_420():
    start = SRC.index("def unwanted(")
    end = SRC.index("\ndef variant_only(")
    ns = {"re": re}
    exec(SRC[start:end], ns)
    assert ns["unwanted"](
        {
            "title": "BMW 420 (F36) 2.0 For Sale",
            "url": "https://www.carfind.co.za/cars-for-sale/BMW-420",
            "description": "",
            "kind": "boat",
        }
    )
    assert not ns["unwanted"](
        {
            "title": "Hobie 16 for sale Cape Town",
            "url": "https://www.gumtree.co.za/boats-watercraft/hobie-16",
            "description": "sailing cat",
            "kind": "boat",
            "price_zar": 45000,
        }
    )


def test_junkmail_photo_urls_prefers_large_blob():
    start = SRC.index("JUNKMAIL_BLOB_IMG = re.compile")
    hosts = SRC.index("PHOTO_HOSTS = {")
    fn_start = SRC.index("def junkmail_photo_urls")
    fn_end = SRC.index("\ndef junk_place(")
    ns = {"re": re, "PHOTO_LIMIT": 30}
    exec("PHOTO_LIMIT = 30\n" + SRC[start:hosts] + SRC[fn_start:fn_end], ns)
    html = (
        '<img src="https://junkmailimages.blob.core.windows.net/thumb/b2ac087c5eed44bc94d41408dfedbf81.jpg">'
        '<img src="https://junkmailimages.blob.core.windows.net/large/b2ac087c5eed44bc94d41408dfedbf81.jpg">'
        '<img src="https://junkmailimages.blob.core.windows.net/thumb/0e2249b79c3842749ad7075d14147184.jpg">'
        '<img src="/logo.png">'
    )
    urls = ns["junkmail_photo_urls"](html)
    assert urls == [
        "https://junkmailimages.blob.core.windows.net/large/b2ac087c5eed44bc94d41408dfedbf81.jpg",
        "https://junkmailimages.blob.core.windows.net/large/0e2249b79c3842749ad7075d14147184.jpg",
    ]


def test_junkmail_posted_reads_relative_age():
    start = SRC.index("def junkmail_posted")
    end = SRC.index("\ndef junkmail_listing_fields")
    ns = {"re": re, "dt": dt, "ZoneInfo": ZoneInfo}
    exec(SRC[start:end], ns)

    class Soup:
        def get_text(self, *a, **k):
            return "Hobie 14 catamaran Posted: > 1 month ago Bronkhorstspruit"

    day = ns["junkmail_posted"](Soup())
    got = dt.date.fromisoformat(day)
    today = dt.datetime.now(ZoneInfo("Africa/Johannesburg")).date()
    assert 20 <= (today - got).days <= 40
