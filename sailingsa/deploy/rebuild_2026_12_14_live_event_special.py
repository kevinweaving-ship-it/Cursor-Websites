#!/usr/bin/env python3
"""Rebuild sailing-roundup 2026-12-14 as a Special Live Event spanning Mirror + Youth."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ISSUE_DIR = ROOT / "sailing-roundup/issues/2026-12-14"
TEMPLATE = Path("/tmp/roundup-live-14/index.html")

MIRROR = "/regatta/2026-12-13-ldyc-mirror-nationals"
YOUTH = "/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship"
HERO = "media/2026-12-13-ldyc-mirror-nationals-hero.jpg"
HERO_ABS = "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/" + HERO

LEAD_HTML = """\
<article class="story story-lead edition-lead" id="sailing-2026-12-14"><header class="story-heading"><h1>Live Event<span class="roundup-edition-no">Special</span></h1><h2 class="edition-headline"><a href="{mirror}">Mirror Nationals</a> and <a href="{youth}">SA Sailing Youth Nationals</a></h2><p class="deck">13 December 2026</p></header><div class="copy"><p class='lede'>This Special Live Event edition covers more than a week: the <a href="https://www.ziptrak.co.za/">Ziptrak</a> <a href="{mirror}">Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a> from 13–15 December, then the <a href="{youth}">SA Sailing Youth National Championship</a> at the same club from 16–21 December. It stays on this URL and expands in place as further races are posted.</p><p>After three races with no discard, <a href="/sailor/grant-ekermans">Grant Ekermans</a> on Soul Surfer leads the 26-boat <a href="/class/mirror">Mirror</a> fleet on 4 points. <a href="/sailor/mark-hawksworth">Mark Hawksworth</a> is second on 7, <a href="/sailor/luke-liebrecht">Luke Liebrecht</a> third on 12. Youth Nationals opens Wednesday 16 December at Lake Deneys.</p></div></article>
""".format(mirror=MIRROR, youth=YOUTH)

MIRROR_HTML = """\
<article class="story story-photo-led event-story" id="2026-12-13-ldyc-mirror-nationals"><header class="story-heading"><p class="kicker"><a href="/class/mirror">MIRROR</a>  ·  <a href="/club/ldyc">LDYC</a></p><h2><a href="{mirror}">Ziptrak Mirror Nationals</a>: <a href="/sailor/grant-ekermans">Grant Ekermans</a> leads after three races at <a href="/club/ldyc">Lake Deneys</a></h2><p class="deck"><a href="{mirror}">2026 Mirror Nationals</a> @ <a href="/club/ldyc">Lake Deneys Yacht Club</a> · 13–15 December · Day 1 of 3 · 26 boats · 3 races</p><p><a href="{mirror}">Mirror Nationals · Live Results</a></p></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="{hero}" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club, 13 December 2026" style="object-fit:contain"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>, 13 December 2026. Soul Surfer (70846) is among the red-sailed Mirrors launching.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-2.jpg" alt="Mirror fleet launching at Lake Deneys" style="object-fit:contain"><figcaption>The <a href="/class/mirror">Mirror</a> fleet launching at Lake Deneys, 13 December 2026.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-3.jpg" alt="Mirrors launching at Lake Deneys Yacht Club" style="object-fit:contain"><figcaption>Two-person Mirrors, red sails and the black class M, at <a href="/club/ldyc">Lake Deneys</a>.</figcaption></figure></div>
<div class="copy"><p class='lede'>The <a href="https://www.ziptrak.co.za/">Ziptrak</a> <a href="{mirror}">2026 Mirror Nationals</a> opened Sunday at <a href="/club/ldyc">Lake Deneys Yacht Club</a>. Three races are in with no discard. Results are provisional from Windsail; this story does not call a winner.</p><p><a href="/sailor/grant-ekermans">Grant Ekermans</a> (<a href="/club/tsc">TSC</a>) on Soul Surfer 70846 holds 4 nett after a 2,1,1. <a href="/sailor/mark-hawksworth">Mark Hawksworth</a> with <a href="/sailor/mika-malan">Mika Malan</a> (<a href="/club/hmyc">HMYC</a>) on Manresa 2 is second on 7. <a href="/sailor/luke-liebrecht">Luke Liebrecht</a> with <a href="/sailor/jordan-van-dyk">Jordan van Dyk</a> (<a href="/club/tsc">TSC</a>) on White Lightning is third on 12.</p><p><a href="/sailor/mark-flack">Mark Flack</a> (<a href="/club/hmyc">HMYC</a>) won race one and sits fourth on 13. The board is one-design Mirror — handicap is unused.</p></div>
<p class="board-label">Live standings — Provisional after 3 races — Day 1 of 3</p>
<div class='board'><table><thead><tr><th>Pos</th><th>Helm</th><th>Crew</th><th>Boat</th><th>Club</th><th>Nett</th></tr></thead><tbody>
<tr><td>1</td><td><a href="/sailor/grant-ekermans">Grant Ekermans</a></td><td></td><td>Soul Surfer 70846</td><td><a href="/club/tsc">TSC</a></td><td>4</td></tr>
<tr><td>2</td><td><a href="/sailor/mark-hawksworth">Mark Hawksworth</a></td><td><a href="/sailor/mika-malan">Mika Malan</a></td><td>Manresa 2 70415</td><td><a href="/club/hmyc">HMYC</a></td><td>7</td></tr>
<tr><td>3</td><td><a href="/sailor/luke-liebrecht">Luke Liebrecht</a></td><td><a href="/sailor/jordan-van-dyk">Jordan van Dyk</a></td><td>White Lightning 48530</td><td><a href="/club/tsc">TSC</a></td><td>12</td></tr>
<tr><td>4</td><td><a href="/sailor/mark-flack">Mark Flack</a></td><td></td><td>69522</td><td><a href="/club/hmyc">HMYC</a></td><td>13</td></tr>
<tr><td>5</td><td><a href="/sailor/duncan-hawksworth">Duncan Hawksworth</a></td><td>Zoë Goble</td><td>69640</td><td><a href="/club/hmyc">HMYC</a></td><td>16</td></tr>
<tr><td>6</td><td><a href="/sailor/gust-funke">Gust Funke</a></td><td><a href="/sailor/kai-funke">Kai Funke</a></td><td>70207</td><td><a href="/club/pyc">PYC</a></td><td>18</td></tr>
<tr><td>7</td><td><a href="/sailor/steve-hegerstrom">Steve Hegerstrom</a></td><td>Sarah Keir</td><td>Shape Shifter 70384</td><td><a href="/club/hmyc">HMYC</a></td><td>24</td></tr>
<tr><td>8</td><td></td><td></td><td>70412</td><td></td><td>29</td></tr>
</tbody></table></div>
<ul class="sources"><li><a href="{mirror}">SailingSA event</a></li><li><a href="https://www.windsail.co.za/resultsseries.php?sid=572">Windsail sid=572</a></li><li><a href="https://www.ziptrak.co.za/">Ziptrak</a></li></ul></article>
""".format(mirror=MIRROR, hero=HERO)

YOUTH_HTML = """\
<article class="story story-classic event-story" id="2026-12-16-ldyc-sa-sailing-youth-national-championship"><header class="story-heading"><p class="kicker"><a href="{youth}">YOUTH NATIONALS</a>  ·  <a href="/club/ldyc">LDYC</a></p><h2><a href="{youth}">SA Sailing Youth National Championship</a> follows at the same venue</h2><p class="deck"><a href="{youth}">2026 SA Sailing Youth National Championship</a> @ <a href="/club/ldyc">Lake Deneys Yacht Club</a> · 16–21 December</p><p><a href="{youth}">Youth Nationals · Event page</a></p></header>
<div class="copy"><p class='lede'>When the <a href="/class/mirror">Mirrors</a> finish on Tuesday, <a href="/club/ldyc">Lake Deneys</a> stays live. The <a href="{youth}">2026 SA Sailing Youth National Championship</a> starts Wednesday 16 December and runs through Monday 21 December — that is why this is a Special Live Event edition, not a Monday-to-Sunday week.</p><p>Results are not on the SailingSA card yet. This story keeps the event URL and will take published fleet leaders, race counts and sailor, class and club links as soon as they are posted. It does not invent a winner.</p></div>
<ul class="sources"><li><a href="{youth}">SailingSA event</a></li></ul></article>
""".format(youth=YOUTH)

ISSUE = {
    "schema_version": "1.0",
    "issue_id": "2026-12-14",
    "title": "Live Event",
    "edition_label": "Special",
    "edition_date": "2026-12-14",
    "updated_at": "2026-12-13",
    "span_start": "2026-12-13",
    "span_end": "2026-12-21",
    "status": "live",
    "series": "Live Event",
    "category": "live_event",
    "articles": [
        {
            "id": "sailing-2026-12-14",
            "type": "feature",
            "headline": "Live Event",
            "editorial_headline": "Mirror Nationals, SA Sailing Youth Nationals",
            "deck": "13 December 2026",
            "byline": "SailingSA",
            "kicker": "SPECIAL",
            "published_at": "2026-12-13",
            "event_id": "sailing-2026-12-14",
            "layout": "lead",
            "hero_image": {
                "url": HERO,
                "caption": "Ziptrak Mirror Nationals at Lake Deneys Yacht Club, 13 December 2026.",
                "credit": "SailingSA",
                "event_id": "2026-12-13-ldyc-mirror-nationals",
            },
            "blocks": [
                {
                    "type": "paragraph",
                    "text": "This Special Live Event edition covers more than a week: the Ziptrak Mirror Nationals at Lake Deneys Yacht Club from 13–15 December, then the SA Sailing Youth National Championship at the same club from 16–21 December.",
                },
                {
                    "type": "paragraph",
                    "text": "After three races with no discard, Grant Ekermans on Soul Surfer leads the 26-boat Mirror fleet on 4 points. Mark Hawksworth is second on 7, Luke Liebrecht third on 12. Youth Nationals opens Wednesday 16 December at Lake Deneys.",
                },
            ],
            "sources": [
                "https://sailingsa.co.za/regatta/2026-12-13-ldyc-mirror-nationals",
                "https://sailingsa.co.za/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship",
            ],
            "review_status": "live",
        },
        {
            "id": "2026-12-13-ldyc-mirror-nationals",
            "type": "regatta_report",
            "headline": "Ziptrak Mirror Nationals: Grant Ekermans leads after three races at Lake Deneys",
            "deck": "2026 Mirror Nationals @ Lake Deneys Yacht Club · 13–15 December · 26 boats · 3 races",
            "byline": "SailingSA",
            "kicker": "REGATTA  ·  LDYC",
            "published_at": "2026-12-14",
            "event_id": "2026-12-13-ldyc-mirror-nationals",
            "layout": "photo-led",
            "hero_image": {"url": HERO, "caption": "Ziptrak Mirror Nationals at Lake Deneys Yacht Club, 13 December 2026."},
            "club": "LDYC",
            "club_name": "Lake Deneys Yacht Club",
            "host_club_slug": "ldyc",
            "start_date": "2026-12-13",
            "end_date": "2026-12-15",
            "entries": 26,
            "races": 3,
            "result_status": "Provisional - Day 1 of 3",
            "week_fact": {
                "slug": "2026-12-13-ldyc-mirror-nationals",
                "title": "Ziptrak Mirror Nationals",
                "club": "LDYC",
                "club_name": "Lake Deneys Yacht Club",
                "host_club_slug": "ldyc",
                "start": "2026-12-13",
                "end": "2026-12-15",
                "entries": 26,
                "races": 3,
                "status": "Provisional - Day 1 of 3",
                "winner": "Grant Ekermans",
                "url": "https://sailingsa.co.za/regatta/2026-12-13-ldyc-mirror-nationals",
            },
            "sources": [
                "https://sailingsa.co.za/regatta/2026-12-13-ldyc-mirror-nationals",
                "https://www.windsail.co.za/resultsseries.php?sid=572",
            ],
            "review_status": "live",
            "club_url": "/club/ldyc",
        },
        {
            "id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
            "type": "regatta_report",
            "headline": "SA Sailing Youth National Championship follows at the same venue",
            "deck": "2026 SA Sailing Youth National Championship @ Lake Deneys Yacht Club · 16–21 December",
            "byline": "SailingSA",
            "kicker": "REGATTA  ·  LDYC",
            "published_at": "2026-12-14",
            "event_id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
            "layout": "classic",
            "club": "LDYC",
            "club_name": "Lake Deneys Yacht Club",
            "host_club_slug": "ldyc",
            "start_date": "2026-12-16",
            "end_date": "2026-12-21",
            "entries": 0,
            "result_status": "Upcoming",
            "sources": [
                "https://sailingsa.co.za/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship",
            ],
            "review_status": "live",
            "club_url": "/club/ldyc",
        },
    ],
}

CARDS = [
    {
        "id": "2026-12-13-ldyc-mirror-nationals",
        "headline": "Ziptrak Mirror Nationals: Grant Ekermans leads after three races at Lake Deneys",
        "deck": "2026 Mirror Nationals @ Lake Deneys Yacht Club · 13–15 December",
        "kicker": "MIRROR  ·  LDYC",
        "image": HERO_ABS,
        "url": "issues/2026-12-14/#2026-12-13-ldyc-mirror-nationals",
    },
    {
        "id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
        "headline": "SA Sailing Youth National Championship follows at the same venue",
        "deck": "2026 SA Sailing Youth National Championship @ Lake Deneys Yacht Club · 16–21 December",
        "kicker": "YOUTH  ·  LDYC",
        "image": "",
        "url": "issues/2026-12-14/#2026-12-16-ldyc-sa-sailing-youth-national-championship",
    },
]

FEED_ITEM = {
    "title": "Live Event — Special",
    "headline": "Mirror Nationals, SA Sailing Youth Nationals",
    "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
    "excerpt": "This Special Live Event edition covers more than a week: the Ziptrak Mirror Nationals at Lake Deneys Yacht Club from 13–15 December, then the SA Sailing Youth National Championship at the same club from 16–21 December. After three races with no discard, Grant Ekermans on Soul Surfer leads the 26-boat Mirror fleet on 4 points.",
    "published_at": "2026-12-13",
    "image": HERO_ABS,
    "image_caption": "Ziptrak Mirror Nationals at Lake Deneys Yacht Club, 13 December 2026.",
    "image_focus": "",
    "source": "Live Event",
    "series": "Live Event",
    "edition_label": "Special",
    "category": "live_event",
    "category_label": "Live Event",
    "pdf": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/edition.pdf",
}

DESC = "13–21 December 2026. Ziptrak Mirror Nationals: Grant Ekermans leads after three races at Lake Deneys — then Youth Nationals at the same club."


def build_html(template: str) -> str:
    html = template
    html = html.replace("<title>Weekly Roundup — 2026-12-14</title>", "<title>Live Event — Special — 2026-12-14</title>")
    html = re.sub(
        r'<meta name="description" content="[^"]*">',
        f'<meta name="description" content="{DESC}">',
        html,
        count=1,
    )
    html = re.sub(
        r'<meta property="og:title" content="[^"]*">',
        '<meta property="og:title" content="Mirror Nationals, SA Sailing Youth Nationals — Live Event Special">',
        html,
        count=1,
    )
    html = re.sub(
        r'<meta property="og:description" content="[^"]*">',
        f'<meta property="og:description" content="{DESC}">',
        html,
        count=1,
    )
    html = re.sub(
        r'<meta name="twitter:title" content="[^"]*">',
        '<meta name="twitter:title" content="Mirror Nationals, SA Sailing Youth Nationals — Live Event Special">',
        html,
        count=1,
    )
    html = re.sub(
        r'<meta name="twitter:description" content="[^"]*">',
        f'<meta name="twitter:description" content="{DESC}">',
        html,
        count=1,
    )
    html = re.sub(
        r'<script type="application/ld\+json">.*?</script>',
        '<script type="application/ld+json">'
        + json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "NewsArticle",
                "headline": "Mirror Nationals, SA Sailing Youth Nationals",
                "datePublished": "2026-12-14",
                "dateModified": "2026-12-13",
                "author": {"@type": "Organization", "name": "SailingSA"},
                "image": [HERO_ABS],
                "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
            },
            ensure_ascii=False,
        )
        + "</script>",
        html,
        count=1,
        flags=re.S,
    )
    html = html.replace(
        "<span>MONDAY 14 DECEMBER 2026</span>",
        "<span>SPECIAL · 13–21 DECEMBER 2026</span>",
    )
    html = html.replace(
        "<h1>Weekly Roundup</h1>",
        '<h1>Live Event<span class="roundup-edition-no">Special</span></h1>',
    )
    start = html.find("<section class='edition-grid'>")
    end = html.find("</section>", start)
    if start < 0 or end < 0:
        raise SystemExit("edition-grid not found")
    inner = LEAD_HTML + MIRROR_HTML + YOUTH_HTML
    html = html[: start + len("<section class='edition-grid'>")] + inner + html[end:]
    if "ussa" in html.lower():
        raise SystemExit("USSA still in HTML")
    sys.path.insert(0, str(ROOT))
    from utils.roundup_jsonld import rewrite_roundup_html

    return rewrite_roundup_html(html)


def main() -> None:
    ISSUE_DIR.mkdir(parents=True, exist_ok=True)
    (ISSUE_DIR / "media").mkdir(exist_ok=True)
    template = TEMPLATE.read_text(encoding="utf-8")
    html = build_html(template)
    (ISSUE_DIR / "index.html").write_text(html, encoding="utf-8")
    (ISSUE_DIR / "issue.json").write_text(json.dumps(ISSUE, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (ISSUE_DIR / "cards.json").write_text(json.dumps(CARDS, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (ISSUE_DIR / "feed-item.json").write_text(json.dumps(FEED_ITEM, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", ISSUE_DIR, "html", len(html))


if __name__ == "__main__":
    main()
