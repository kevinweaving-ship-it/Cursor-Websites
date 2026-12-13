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
if not TEMPLATE.exists():
    TEMPLATE = ISSUE_DIR / "index.html"

MIRROR = "/regatta/2026-12-13-ldyc-mirror-nationals"
YOUTH = "/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship"
HERO = "media/2026-12-13-ldyc-mirror-nationals-hero.jpg"
HERO_ABS = "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/" + HERO

LEAD_HTML = """\
<article class="story story-lead edition-lead" id="sailing-2026-12-14"><header class="story-heading"><h1>Live Event<span class="roundup-edition-no">Special</span></h1><h2 class="edition-headline"><a href="{mirror}">Mirror Nationals</a> and <a href="{youth}">SA Sailing Youth Nationals</a></h2><p class="deck">13 December 2026</p></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="{hero}" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club, 13 December 2026"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>, 13 December 2026.</figcaption></figure></div>
<div class="copy"><p class='lede'>The <a href="https://www.ziptrak.co.za/">Ziptrak</a> <a href="{mirror}">Mirror Nationals</a> opened Sunday at <a href="/club/ldyc">Lake Deneys Yacht Club</a>. After three races with no discard, <a href="/sailor/grant-ekermans">Grant Ekermans</a> on Soul Surfer leads the 26-boat <a href="/class/mirror">Mirror</a> fleet on 4 points. <a href="/sailor/mark-hawksworth">Mark Hawksworth</a> is second on 7, <a href="/sailor/luke-liebrecht">Luke Liebrecht</a> third on 12. The <a href="{youth}">SA Sailing Youth National Championship</a> starts Wednesday 16 December at the same club.</p></div></article>
""".format(mirror=MIRROR, youth=YOUTH, hero=HERO)

MIRROR_HTML = """\
<article class="story story-photo-led event-story" id="2026-12-13-ldyc-mirror-nationals"><header class="story-heading"><p class="kicker"><a href="/class/mirror">MIRROR</a>  ·  <a href="/club/ldyc">LDYC</a></p><h2><a href="{mirror}">Ziptrak Mirror Nationals</a>: <a href="/sailor/grant-ekermans">Grant Ekermans</a> leads after three races at <a href="/club/ldyc">Lake Deneys</a></h2><p class="deck"><a href="{mirror}">2026 Mirror Nationals</a> @ <a href="/club/ldyc">Lake Deneys Yacht Club</a> · 13–15 December · Day 1 of 3</p><p><a href="{mirror}">Mirror Nationals · Live Results</a></p></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="{hero}" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club, 13 December 2026"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>, 13 December 2026.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-2.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-3.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-4.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-5.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-6.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-7.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-8.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-9.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-10.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="{mirror}">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure></div>
<div class="copy"><p class='lede'>The <a href="https://www.ziptrak.co.za/">Ziptrak</a> <a href="{mirror}">2026 Mirror Nationals</a> opened Sunday at <a href="/club/ldyc">Lake Deneys Yacht Club</a>. Three races are in with no discard.</p><p><a href="/sailor/grant-ekermans">Grant Ekermans</a> (<a href="/club/tsc">TSC</a>) on Soul Surfer 70846 holds 4 nett after a 2,1,1. <a href="/sailor/mark-hawksworth">Mark Hawksworth</a> with <a href="/sailor/mika-malan">Mika Malan</a> (<a href="/club/hmyc">HMYC</a>) on Manresa 2 is second on 7. <a href="/sailor/luke-liebrecht">Luke Liebrecht</a> with <a href="/sailor/jordan-van-dyk">Jordan van Dyk</a> (<a href="/club/tsc">TSC</a>) on White Lightning is third on 12.</p></div>
<h3 class='board-label'>Mirror · 26 entries</h3>
<p><a href="/sailor/grant-ekermans">Grant Ekermans</a> led the provisional standings on 4 nett points. <a href="/sailor/mark-hawksworth">Mark Hawksworth</a> with <a href="/sailor/mika-malan">Mika Malan</a> was second on 7 nett points. <a href="/sailor/luke-liebrecht">Luke Liebrecht</a> with <a href="/sailor/jordan-van-dyk">Jordan van Dyk</a> was third on 12 nett points.</p>
<div class='board'><table><thead><tr><th>Rank</th><th>Helm</th><th>Crew</th><th>Club</th><th>Sail No</th><th>Nett</th></tr></thead><tbody>
<tr><td>1st</td><td><a href="/sailor/grant-ekermans">Grant Ekermans</a></td><td></td><td><a href="/club/tsc">TSC</a></td><td>70846</td><td>4</td></tr>
<tr><td>2nd</td><td><a href="/sailor/mark-hawksworth">Mark Hawksworth</a></td><td><a href="/sailor/mika-malan">Mika Malan</a></td><td><a href="/club/hmyc">HMYC</a></td><td>70415</td><td>7</td></tr>
<tr><td>3rd</td><td><a href="/sailor/luke-liebrecht">Luke Liebrecht</a></td><td><a href="/sailor/jordan-van-dyk">Jordan van Dyk</a></td><td><a href="/club/tsc">TSC</a></td><td>48530</td><td>12</td></tr>
</tbody></table></div>
<h3 class='board-label'>Headline Sponsor</h3>
<p><a href="https://www.ziptrak.co.za/"><img src="/artwork/Sponsor Logo/Ziptrak.svg" alt="Ziptrak" width="160" height="46"></a></p>
</article>
""".format(mirror=MIRROR, hero=HERO)

YOUTH_HTML = """\
<article class="story story-classic event-story" id="2026-12-16-ldyc-sa-sailing-youth-national-championship"><header class="story-heading"><p class="kicker"><a href="{youth}">YOUTH NATIONALS</a>  ·  <a href="/club/ldyc">LDYC</a></p><h2><a href="{youth}">SA Sailing Youth National Championship</a> starts Wednesday at <a href="/club/ldyc">Lake Deneys</a></h2><p class="deck"><a href="{youth}">2026 SA Sailing Youth National Championship</a> @ <a href="/club/ldyc">Lake Deneys Yacht Club</a> · 16–21 December</p><p><a href="{youth}">Youth Nationals · Event page</a></p></header>
<div class="copy"><p class='lede'>The <a href="{youth}">SA Sailing Youth National Championship</a> starts Wednesday 16 December at <a href="/club/ldyc">Lake Deneys Yacht Club</a> and runs through Monday 21 December.</p></div>
</article>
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
                    "text": "The Ziptrak Mirror Nationals opened Sunday at Lake Deneys Yacht Club. After three races with no discard, Grant Ekermans on Soul Surfer leads the 26-boat Mirror fleet on 4 points. Mark Hawksworth is second on 7, Luke Liebrecht third on 12. The SA Sailing Youth National Championship starts Wednesday 16 December at the same club.",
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
            ],
            "review_status": "live",
            "club_url": "/club/ldyc",
        },
        {
            "id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
            "type": "regatta_report",
            "headline": "SA Sailing Youth National Championship starts Wednesday at Lake Deneys",
            "deck": "2026 SA Sailing Youth National Championship @ Lake Deneys Yacht Club · 16–21 December",
            "blocks": [
                {
                    "type": "paragraph",
                    "text": "The SA Sailing Youth National Championship starts Wednesday 16 December at Lake Deneys Yacht Club and runs through Monday 21 December.",
                },
            ],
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
        "headline": "SA Sailing Youth National Championship starts Wednesday at Lake Deneys",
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
    "excerpt": "The Ziptrak Mirror Nationals opened Sunday at Lake Deneys Yacht Club. After three races with no discard, Grant Ekermans on Soul Surfer leads the 26-boat Mirror fleet on 4 points. The SA Sailing Youth National Championship starts Wednesday 16 December at the same club.",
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
                "datePublished": "2026-12-13",
                "dateModified": "2026-12-13",
                "author": {"@type": "Organization", "name": "SailingSA"},
                "publisher": {
                    "@type": "NewsMediaOrganization",
                    "@id": "https://sailingsa.co.za/#organization",
                    "name": "SailingSA",
                    "url": "https://sailingsa.co.za/",
                    "logo": {
                        "@type": "ImageObject",
                        "url": "https://sailingsa.co.za/assets/logos/sailingsa-logo.png",
                    },
                },
                "image": [HERO_ABS],
                "url": "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
                "isAccessibleForFree": True,
                "inLanguage": "en-ZA",
                "articleSection": "Sailing",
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
