#!/usr/bin/env python3
"""Rebuild 2026-12-16 on the standard weekly roundup template (clone 2026-11-30)."""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

LIVE = Path("/var/www/sailingsa/sailing-roundup")
try:
    REPO = Path(__file__).resolve().parents[2] / "sailing-roundup"
except IndexError:
    REPO = Path("/agent/repos/Cursor-Websites/sailing-roundup")

ISSUE = "2026-12-16"
CANON = f"https://sailingsa.co.za/sailing-roundup/issues/{ISSUE}/"
YN = "/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship"
C31 = "/regatta/2026-12-16-cape-31-nationals"
SOL = "/regatta/2026-12-19-hmyc-soling-amp-flying-15-039-s-nationals-and-505-039-s-regionals"
DESC = (
    "16–21 December 2026. SA Sailing Youth Nationals opens at Lake Deneys with 34 entries so far. "
    "Cape 31 Nationals at Royal Cape and Soling, Flying 15 Nationals and 505 Regionals at Henley Midmar run the same week."
)
HEADLINE = "SA Sailing Youth Nationals and Cape 31 Nationals and Soling & Flying 15 Nationals"
OG_IMG = f"{CANON}media/2026-sa-sailing-youth-nationals-poster.jpg"


def _root() -> Path:
    if (LIVE / "issues/2026-12-07/index.html").is_file():
        return LIVE
    return REPO


def _template_path(root: Path) -> Path:
    for name in ("2026-12-07", "2026-12-14", "2026-11-30"):
        p = root / f"issues/{name}/index.html"
        if p.is_file():
            return p
    raise SystemExit("no weekly roundup template")


def _style_and_script(template: str) -> tuple[str, str]:
    styles = re.findall(r"<style\b[^>]*>.*?</style>", template, re.S | re.I)
    if not styles:
        raise SystemExit("no style in weekly template")
    style = "".join(styles)
    sm = re.search(r"<script>.*?</script>\s*</body>", template, re.S)
    script = sm.group(0) if sm else "</body>"
    script = script.replace('data-issue="2026-11-30"', f'data-issue="{ISSUE}"')
    return style, script


def _html(style: str, script: str) -> str:
    nav = (
        f'<nav class="roundup-issue-nav" aria-label="Adjacent published roundups" data-issue="{ISSUE}">'
        '<a class="roundup-nav-newer" data-direction="newer" rel="next" hidden><span>← Newer roundup</span><time></time></a>'
        '<a class="roundup-nav-archive" href="/sailing-roundup/">All editions</a>'
        '<a class="roundup-nav-older" data-direction="older" rel="prev" hidden><span>Older roundup →</span><time></time></a>'
        "</nav>"
    )
    body = f"""<body class="weekly-roundup-edition"><main class='paper'><header class='masthead'><a href='https://sailingsa.co.za/'><img class='ssa-logo' src='https://sailingsa.co.za/assets/logos/sailingsa-logo.png' alt='SailingSA'></a></header><div class='folio'><span>WEDNESDAY 16 DECEMBER 2026</span><span>South Africa</span></div>{nav}<section class='edition-grid'>
<article class="story story-lead edition-lead" id="sailing-{ISSUE}"><header class="story-heading"><h1>Weekly Roundup<span class="roundup-edition-no">Edition 1</span></h1><h2 class="edition-headline"><a href="{YN}">SA Sailing Youth Nationals</a> and <a href="{C31}">Cape 31 Nationals</a> and <a href="{SOL}">Soling &amp; Flying 15 Nationals</a></h2><p class="deck">16–21 December 2026</p></header><div class="copy"><p class='lede'>The <a href="{YN}">SA Sailing Youth National Championship</a> opens at <a href="/club/ldyc">Lake Deneys Yacht Club</a> with <strong>34 entries</strong> so far. Optimist A and Optimist B are staged; more fleets land as Windsail updates.</p><p>The same week: <a href="{C31}">Cape 31 Nationals</a> at <a href="/club/rcyc">Royal Cape Yacht Club</a> (16–20 December) and <a href="{SOL}">Soling &amp; Flying 15 Nationals and 505 Regionals</a> at <a href="/club/hmyc">Henley Midmar Yacht Club</a> (19–21 December).</p></div></article>
<article class="story story-photo-led event-story" id="2026-12-16-ldyc-sa-sailing-youth-national-championship"><header class="story-heading"><p class="kicker"><a href="/class/optimist">OPTIMIST A</a> / <a href="/class/optimist">OPTIMIST B</a>  ·  <a href="/club/ldyc">LDYC</a></p><h2><a href="{YN}">SA Sailing Youth Nationals</a> starts soon at <a href="/club/ldyc">Lake Deneys</a></h2><p class="deck"><a href="{YN}">2026 SA Sailing Youth National Championship</a> @ <a href="/club/ldyc">Lake Deneys Yacht Club</a> · 16–21 December · 34 entries so far</p><p><a href="{YN}">Youth Nationals · Event page</a></p></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="media/2026-sa-sailing-youth-nationals-poster.jpg" alt="SA Sailing Youth Nationals 2026, Lake Deneys Yacht Club, 16–21 December" style="object-fit:contain"><figcaption><a href="{YN}">SA Sailing Youth Nationals 2026</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure></div>
<div class="copy"><p class='lede'>Racing has not started. Optimist A and Optimist B are on the Event URL. Further classes and scores follow Windsail as the club loads them.</p></div></article>
<article class="story story-classic event-story" id="2026-12-16-cape-31-nationals"><header class="story-heading"><p class="kicker"><a href="/class/cape-31">CAPE 31</a>  ·  <a href="/club/rcyc">RCYC</a></p><h2><a href="{C31}">Cape 31 Nationals</a> at <a href="/club/rcyc">Royal Cape</a></h2><p class="deck"><a href="{C31}">Cape 31 Nationals</a> @ <a href="/club/rcyc">Royal Cape Yacht Club</a> · 16–20 December</p><p><a href="{C31}">Cape 31 Nationals · Event page</a></p></header><div class="copy"><p>The Cape 31 Nationals run 16–20 December at Royal Cape. Entries are still opening on the event page.</p></div></article>
<article class="story story-classic event-story" id="2026-12-19-hmyc-soling-amp-flying-15-039-s-nationals-and-505-039-s-regionals"><header class="story-heading"><p class="kicker"><a href="/class/soling">SOLING</a> / <a href="/class/flying-15">FLYING 15</a> / <a href="/class/505">505</a>  ·  <a href="/club/hmyc">HMYC</a></p><h2><a href="{SOL}">Soling &amp; Flying 15 Nationals and 505 Regionals</a> at <a href="/club/hmyc">Henley Midmar</a></h2><p class="deck"><a href="{SOL}">Soling &amp; Flying 15 Nationals and 505 Regionals</a> @ <a href="/club/hmyc">Henley Midmar Yacht Club</a> · 19–21 December</p><p><a href="{SOL}">Event page</a></p></header><div class="copy"><p>Soling and Flying 15 Nationals and the 505 Regionals sit 19–21 December at Henley Midmar.</p></div></article>
</section>{nav}</main>"""
    gsc = (
        f'<link rel="canonical" href="{CANON}">'
        '<meta name="robots" content="index, follow">'
        f'<meta name="description" content="{DESC}">'
        '<meta property="og:type" content="article">'
        '<meta property="og:site_name" content="SailingSA">'
        f'<meta property="og:title" content="{HEADLINE} — {ISSUE}">'
        f'<meta property="og:description" content="{DESC}">'
        f'<meta property="og:url" content="{CANON}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{HEADLINE} — {ISSUE}">'
        f'<meta name="twitter:description" content="{DESC}">'
        f'<meta property="og:image" content="{OG_IMG}">'
        f'<meta name="twitter:image" content="{OG_IMG}">'
        '<script type="application/ld+json">'
        + json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "NewsArticle",
                "headline": "Weekly Roundup",
                "datePublished": "2026-12-16T06:00:00+02:00",
                "dateModified": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                "author": {"@type": "Organization", "name": "SailingSA"},
                "publisher": {
                    "@type": "NewsMediaOrganization",
                    "name": "SailingSA",
                    "url": "https://sailingsa.co.za/",
                    "logo": {
                        "@type": "ImageObject",
                        "url": "https://sailingsa.co.za/assets/logos/sailingsa-logo.png",
                    },
                },
                "mainEntityOfPage": {"@type": "WebPage", "@id": CANON},
                "url": CANON,
                "articleSection": "Sailing",
                "inLanguage": "en-ZA",
                "image": [OG_IMG],
                "about": [{"@type": "Thing", "name": HEADLINE, "sport": "Sailing", "url": f"https://sailingsa.co.za{YN}"}],
            }
        )
        + "</script>"
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>Weekly Roundup — {ISSUE}</title>"
        f"{style}<!-- ssa-gsc -->{gsc}<!-- /ssa-gsc --></head>"
        f"{body}{script if script.endswith('</body>') else script + '</body>'}</html>\n"
    )


def _patch_feed(feed_path: Path) -> None:
    if not feed_path.is_file():
        return
    feed = json.loads(feed_path.read_text(encoding="utf-8"))
    items = feed if isinstance(feed, list) else feed.get("items") or []
    found = False
    for it in items:
        url = str(it.get("url") or "")
        if ISSUE not in url:
            continue
        it["title"] = f"Weekly Roundup — {ISSUE}"
        it["headline"] = HEADLINE
        it["excerpt"] = DESC
        it["published_at"] = ISSUE
        it["image"] = OG_IMG
        it["source"] = "Weekly Roundup"
        it["category"] = "weekend_roundup"
        found = True
    if not found:
        items.insert(
            0,
            {
                "title": f"Weekly Roundup — {ISSUE}",
                "headline": HEADLINE,
                "url": CANON,
                "excerpt": DESC,
                "published_at": ISSUE,
                "image": OG_IMG,
                "image_caption": "SA Sailing Youth Nationals 2026 at Lake Deneys Yacht Club.",
                "image_focus": "",
                "source": "Weekly Roundup",
                "category": "weekend_roundup",
                "pdf": f"{CANON}edition.pdf",
            },
        )
        if not isinstance(feed, list):
            feed["items"] = items
    feed_path.write_text(json.dumps(feed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _patch_cards(cards_path: Path) -> None:
    if not cards_path.is_file():
        return
    data = json.loads(cards_path.read_text(encoding="utf-8"))
    issues = data.get("issues") or []
    cards = [
        {
            "id": "2026-12-16-ldyc-sa-sailing-youth-national-championship",
            "headline": "SA Sailing Youth Nationals starts soon at Lake Deneys",
            "deck": "2026 SA Sailing Youth National Championship @ Lake Deneys Yacht Club · 16–21 December · 34 entries so far",
            "kicker": "OPTIMIST A / OPTIMIST B  ·  LDYC",
            "image": OG_IMG,
            "url": f"issues/{ISSUE}/#2026-12-16-ldyc-sa-sailing-youth-national-championship",
        },
        {
            "id": "2026-12-16-cape-31-nationals",
            "headline": "Cape 31 Nationals at Royal Cape",
            "deck": "Cape 31 Nationals @ Royal Cape Yacht Club · 16–20 December",
            "kicker": "CAPE 31  ·  RCYC",
            "image": "",
            "url": f"issues/{ISSUE}/#2026-12-16-cape-31-nationals",
        },
        {
            "id": "2026-12-19-hmyc-soling-amp-flying-15-039-s-nationals-and-505-039-s-regionals",
            "headline": "Soling & Flying 15 Nationals and 505 Regionals at Henley Midmar",
            "deck": "Soling & Flying 15 Nationals and 505 Regionals @ Henley Midmar Yacht Club · 19–21 December",
            "kicker": "SOLING / FLYING 15 / 505  ·  HMYC",
            "image": "",
            "url": f"issues/{ISSUE}/#2026-12-19-hmyc-soling-amp-flying-15-039-s-nationals-and-505-039-s-regionals",
        },
    ]
    found = False
    for it in issues:
        if it.get("issue_id") == ISSUE:
            it["edition_date"] = ISSUE
            it["html"] = f"issues/{ISSUE}/"
            it["cards"] = cards
            found = True
            break
    if not found:
        issues.insert(0, {"issue_id": ISSUE, "edition_date": ISSUE, "html": f"issues/{ISSUE}/", "pdf": f"issues/{ISSUE}/edition.pdf", "cards": cards})
        data["issues"] = issues
    cards_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    root = _root()
    template = _template_path(root).read_text(encoding="utf-8", errors="replace")
    style, script = _style_and_script(template)
    html = _html(style, script)
    if "SPECIAL" in html or "hero-poster" in html or "fonts.googleapis.com" in html:
        raise SystemExit("rebuild still contains special/poster/google-font chrome")
    if "Weekly Roundup" not in html or "WEDNESDAY 16 DECEMBER 2026" not in html:
        raise SystemExit("missing weekly folio/title")
    dest_dir = root / f"issues/{ISSUE}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / "index.html"
    if dest.is_file():
        shutil.copy2(dest, dest.with_suffix(".html.bak-stdrebuild"))
    dest.write_text(html, encoding="utf-8")
    issue = {
        "schema_version": "1.0",
        "issue_id": ISSUE,
        "title": "Weekly Roundup",
        "edition_date": ISSUE,
        "status": "published",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    (dest_dir / "issue.json").write_text(json.dumps(issue, indent=2) + "\n", encoding="utf-8")
    _patch_feed(root / "feed.json")
    _patch_cards(root / "cards.json")
    print("wrote", dest, "bytes", dest.stat().st_size)


if __name__ == "__main__":
    main()
