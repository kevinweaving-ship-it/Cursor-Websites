#!/usr/bin/env python3
"""Rebuild 2026-12-16 as a YN-only live special on the weekly roundup template."""
from __future__ import annotations

import json
import os
import re
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

LIVE = Path("/var/www/sailingsa/sailing-roundup")
try:
    REPO = Path(__file__).resolve().parents[2] / "sailing-roundup"
except IndexError:
    REPO = Path("/agent/repos/Cursor-Websites/sailing-roundup")

ISSUE = "2026-12-16"
CANON = f"https://sailingsa.co.za/sailing-roundup/issues/{ISSUE}/"
YN_RID = "2026-12-16-ldyc-sa-sailing-youth-national-championship"
YN = f"/regatta/{YN_RID}"
HERO_FILE = "ldyc-youth-nationals-live-aerial.jpg"
OG_IMG = f"{CANON}media/{HERO_FILE}"
HEADLINE = "SA Sailing Youth Nationals"
TITLE = "Special Roundup — 2026-12-16"
API = "https://sailingsa.co.za/api/regattas/with-counts?limit=80&q=youth"

CLASS_HREF = {
    "dabchick": "/class/dabchick",
    "ilca 4": "/class/ilca-4",
    "ilca 4.7": "/class/ilca-4",
    "ilca 6": "/class/ilca-6",
    "mirror": "/class/mirror",
    "hobie": "/class/hobie-16",
    "hobie 16": "/class/hobie-16",
    "optimist a": "/class/optimist",
    "optimist b": "/class/optimist",
    "optimist": "/class/optimist",
}


def _root() -> Path:
    if os.environ.get("ROUNDUP_LIVE") == "1" and (LIVE / f"issues/{ISSUE}/index.html").is_file():
        return LIVE
    return REPO


def _template_path(root: Path) -> Path:
    for name in (ISSUE, "2026-12-07", "2026-12-14", "2026-11-30"):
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
    script = script.replace('data-issue="2026-12-07"', f'data-issue="{ISSUE}"')
    script = script.replace('data-issue="2026-12-14"', f'data-issue="{ISSUE}"')
    return style, script


def _class_href(name: str) -> str:
    key = re.sub(r"\s+", " ", (name or "").strip().lower())
    if key in CLASS_HREF:
        return CLASS_HREF[key]
    for prefix, href in CLASS_HREF.items():
        if key.startswith(prefix):
            return href
    slug = re.sub(r"[^a-z0-9]+", "-", key).strip("-")
    return f"/class/{slug}" if slug else "/classes"


def _yn_from_event_url() -> tuple[int, list[tuple[str, int]]]:
    try:
        with urllib.request.urlopen(API, timeout=20) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
    except Exception:
        rows = []
    if not isinstance(rows, list):
        rows = []
    parent = next((r for r in rows if str(r.get("regatta_id") or "") == YN_RID), None)
    if not parent:
        return 92, [
            ("Dabchick", 26),
            ("ILCA 4", 5),
            ("ILCA 6", 16),
            ("Mirror", 9),
            ("Optimist A", 19),
            ("Optimist B", 17),
        ]
    kids = parent.get("children") or []
    fleets: list[tuple[str, int]] = []
    for kid in kids:
        name = str(
            kid.get("fleet_label")
            or kid.get("sole_class_name")
            or kid.get("event_name")
            or kid.get("name")
            or ""
        ).strip()
        n = int(kid.get("entries_count") or kid.get("entries") or 0)
        if name:
            fleets.append((name, n))
    total = int(parent.get("entries_count") or parent.get("entries") or 0)
    if not total:
        total = sum(n for _, n in fleets)
    return total, fleets


def _fleet_sentence(fleets: list[tuple[str, int]]) -> str:
    bits = []
    for name, n in fleets:
        href = _class_href(name)
        bits.append(f'<a href="{href}">{name}</a> ({n})')
    if not bits:
        return "the fleets are still filling"
    if len(bits) == 1:
        return bits[0]
    return ", ".join(bits[:-1]) + " and " + bits[-1]


def _kicker(fleets: list[tuple[str, int]]) -> str:
    parts = []
    for name, _n in fleets:
        href = _class_href(name)
        parts.append(f'<a href="{href}">{name.upper()}</a>')
    joined = " / ".join(parts) if parts else '<a href="/class/optimist">OPTIMIST</a>'
    return f'{joined}  ·  <a href="/club/ldyc">LDYC</a>'


def _desc(total: int, fleets: list[tuple[str, int]]) -> str:
    fleet_txt = ", ".join(f"{name} {n}" for name, n in fleets) or "fleets still filling"
    return (
        f"SA Sailing Youth Nationals is live at Lake Deneys Yacht Club, 16–21 December 2026. "
        f"Today is practice and setup; racing starts 17 December. "
        f"{total} entries so far: {fleet_txt}."
    )


def _html(style: str, script: str, total: int, fleets: list[tuple[str, int]]) -> str:
    desc = _desc(total, fleets)
    kicker = _kicker(fleets)
    fleet_sentence = _fleet_sentence(fleets)
    nav = (
        f'<nav class="roundup-issue-nav" aria-label="Adjacent published roundups" data-issue="{ISSUE}">'
        '<a class="roundup-nav-newer" data-direction="newer" rel="next" hidden><span>← Newer roundup</span><time></time></a>'
        '<a class="roundup-nav-archive" href="/sailing-roundup/">All editions</a>'
        '<a class="roundup-nav-older" data-direction="older" rel="prev" hidden><span>Older roundup →</span><time></time></a>'
        "</nav>"
    )
    body = f"""<body class="weekly-roundup-edition"><main class='paper'><header class='masthead'><a href='https://sailingsa.co.za/'><img class='ssa-logo' src='https://sailingsa.co.za/assets/logos/sailingsa-logo.png' alt='SailingSA'></a></header><div class='folio'><span>WEDNESDAY 16 DECEMBER 2026</span><span>South Africa</span></div>{nav}<section class='edition-grid'>
<article class="story story-lead edition-lead" id="sailing-{ISSUE}"><header class="story-heading"><h1>Special Roundup<span class="roundup-edition-no">Live</span></h1><h2 class="edition-headline"><a href="{YN}">SA Sailing Youth Nationals</a></h2><p class="deck">16 December 2026</p></header><div class="copy"><p class='lede'>The <a href="{YN}">SA Sailing Youth National Championship</a> is underway at <a href="/club/ldyc">Lake Deneys Yacht Club</a>, 16–21 December. Today is practice and setup. Racing starts 17 December. <strong>{total} boats</strong> so far: {fleet_sentence}.</p></div></article>
<article class="story story-photo-led event-story" id="{YN_RID}"><header class="story-heading"><p class="kicker">{kicker}</p><h2><a href="{YN}">SA Sailing Youth Nationals</a> at <a href="/club/ldyc">Lake Deneys</a></h2></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="media/{HERO_FILE}" alt="Lake Deneys Yacht Club from the air at Youth Nationals 2026"><figcaption>Lake Deneys Yacht Club, host of Youth Nationals 2026.</figcaption></figure></div></article>
</section>{nav}</main>"""
    gsc = (
        f'<link rel="canonical" href="{CANON}">'
        '<meta name="robots" content="index, follow">'
        f'<meta name="description" content="{desc}">'
        '<meta property="og:type" content="article">'
        '<meta property="og:site_name" content="SailingSA">'
        f'<meta property="og:title" content="{HEADLINE} — {ISSUE}">'
        f'<meta property="og:description" content="{desc}">'
        f'<meta property="og:url" content="{CANON}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{HEADLINE} — {ISSUE}">'
        f'<meta name="twitter:description" content="{desc}">'
        f'<meta property="og:image" content="{OG_IMG}">'
        f'<meta name="twitter:image" content="{OG_IMG}">'
        '<script type="application/ld+json">'
        + json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "NewsArticle",
                "headline": HEADLINE,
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
        f"<title>{TITLE}</title>"
        f"{style}<!-- ssa-gsc -->{gsc}<!-- /ssa-gsc --></head>"
        f"{body}{script if script.endswith('</body>') else script + '</body>'}</html>\n"
    )


def _issue_json(total: int, fleets: list[tuple[str, int]], desc: str) -> dict:
    caption = "Lake Deneys Yacht Club, host of Youth Nationals 2026."
    hero = {"url": f"media/{HERO_FILE}", "caption": caption}
    return {
        "schema_version": "1.0",
        "issue_id": ISSUE,
        "title": "Live Event",
        "edition_label": "Special",
        "edition_date": ISSUE,
        "updated_at": ISSUE,
        "span_start": ISSUE,
        "span_end": "2026-12-21",
        "status": "live",
        "series": "Live Event",
        "category": "live_event",
        "articles": [
            {
                "id": f"sailing-{ISSUE}",
                "type": "feature",
                "headline": "Live Event",
                "editorial_headline": HEADLINE,
                "deck": "16 December 2026",
                "byline": "SailingSA",
                "kicker": "SPECIAL",
                "published_at": ISSUE,
                "event_id": f"sailing-{ISSUE}",
                "layout": "lead",
                "hero_image": hero,
                "blocks": [{"type": "paragraph", "text": desc}],
                "sources": [f"https://sailingsa.co.za{YN}"],
                "review_status": "live",
            },
            {
                "id": YN_RID,
                "type": "regatta_report",
                "headline": HEADLINE,
                "deck": f"2026 SA Sailing Youth National Championship @ Lake Deneys Yacht Club · practice and setup · racing from 17 December · {total} boats so far",
                "byline": "SailingSA",
                "kicker": "REGATTA  ·  LDYC",
                "published_at": ISSUE,
                "event_id": YN_RID,
                "layout": "classic",
                "club": "LDYC",
                "club_name": "Lake Deneys Yacht Club",
                "host_club_slug": "ldyc",
                "start_date": ISSUE,
                "end_date": "2026-12-21",
                "entries": total,
                "result_status": "Provisional",
                "hero_image": hero,
                "blocks": [{"type": "paragraph", "text": desc}],
                "sources": [f"https://sailingsa.co.za{YN}"],
                "review_status": "live",
                "week_fact": {
                    "slug": YN_RID,
                    "title": "SA Sailing Youth National Championship",
                    "club": "LDYC",
                    "start": ISSUE,
                    "end": "2026-12-21",
                    "entries": total,
                    "status": "Provisional",
                },
            },
        ],
    }


def _feed_item(desc: str) -> dict:
    return {
        "title": "Live Event — Special",
        "headline": HEADLINE,
        "url": CANON,
        "excerpt": desc,
        "published_at": ISSUE,
        "image": OG_IMG,
        "image_caption": "SA Sailing Youth Nationals 2026 at Lake Deneys Yacht Club.",
        "image_focus": "",
        "source": "Weekly Roundup",
        "category": "weekend_roundup",
        "pdf": f"{CANON}edition.pdf",
    }


def _patch_feed(feed_path: Path, desc: str) -> None:
    if not feed_path.is_file():
        return
    feed = json.loads(feed_path.read_text(encoding="utf-8"))
    items = feed if isinstance(feed, list) else feed.get("items") or []
    kept = []
    yn_item = None
    for it in items:
        url = str(it.get("url") or "")
        if ISSUE in url:
            it.update(_feed_item(desc))
            yn_item = it
            continue
        kept.append(it)
    if yn_item is None:
        yn_item = _feed_item(desc)
    kept.insert(0, yn_item)
    if isinstance(feed, list):
        feed_path.write_text(json.dumps(kept, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return
    feed["items"] = kept
    feed_path.write_text(json.dumps(feed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _patch_cards(cards_path: Path, total: int, fleets: list[tuple[str, int]]) -> None:
    if not cards_path.is_file():
        return
    data = json.loads(cards_path.read_text(encoding="utf-8"))
    issues = data.get("issues") or []
    kicker_plain = " / ".join(name.upper() for name, _n in fleets) + "  ·  LDYC"
    cards = [
        {
            "id": YN_RID,
            "headline": "SA Sailing Youth Nationals live at Lake Deneys",
            "deck": f"2026 SA Sailing Youth National Championship @ Lake Deneys Yacht Club · practice and setup · racing from 17 December · {total} boats so far",
            "kicker": kicker_plain,
            "image": OG_IMG,
            "url": f"issues/{ISSUE}/#{YN_RID}",
        }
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


def _copy_hero(dest_dir: Path) -> None:
    media = dest_dir / "media"
    media.mkdir(parents=True, exist_ok=True)
    dest = media / HERO_FILE
    src_candidates = [
        dest,
        Path(__file__).resolve().parents[2] / f"sailing-roundup/issues/{ISSUE}/media/{HERO_FILE}",
        Path(__file__).resolve().parents[2] / f"sailing-roundup/issues/{ISSUE}/media/{HERO_FILE}",
        Path("/home/ubuntu/.cursor/projects/agent-repos-Cursor-Websites/assets/01a27df6-9ab8-7d82-a81a-2b1d31fe65c8.jpg"),
        Path("/home/ubuntu/.cursor/projects/agent-repos-Cursor-Websites/assets/9e82641a-1495-42d3-b899-bd25974bf774.png"),
    ]
    src = next((p for p in src_candidates if p.is_file()), None)
    if src is None:
        raise SystemExit("YN live grounds photo missing")
    if src.resolve() != dest.resolve():
        if src.suffix.lower() in {".png", ".webp"}:
            from PIL import Image

            Image.open(src).convert("RGB").save(dest, "JPEG", quality=88, optimize=True)
        else:
            shutil.copy2(src, dest)


def main() -> None:
    root = _root()
    total, fleets = _yn_from_event_url()
    desc = _desc(total, fleets)
    template = _template_path(root).read_text(encoding="utf-8", errors="replace")
    style, script = _style_and_script(template)
    html = _html(style, script, total, fleets)
    if "hero-poster" in html or "fonts.googleapis.com" in html or "SPECIAL ·" in html:
        raise SystemExit("rebuild still contains special/poster/google-font chrome")
    if "Cape 31" in html or "Flying 15" in html or "Soling" in html:
        raise SystemExit("YN-only special still mentions other events")
    if "Special Roundup" not in html or "WEDNESDAY 16 DECEMBER 2026" not in html:
        raise SystemExit("missing special/folio")
    if HERO_FILE not in html:
        raise SystemExit("missing lake grounds hero")
    dest_dir = root / f"issues/{ISSUE}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    _copy_hero(dest_dir)
    dest = dest_dir / "index.html"
    if dest.is_file():
        shutil.copy2(dest, dest.with_suffix(".html.bak-ynlive"))
    dest.write_text(html, encoding="utf-8")
    issue = _issue_json(total, fleets, desc)
    (dest_dir / "issue.json").write_text(json.dumps(issue, indent=2) + "\n", encoding="utf-8")
    _patch_feed(root / "feed.json", desc)
    _patch_cards(root / "cards.json", total, fleets)
    print("wrote", dest, "bytes", dest.stat().st_size, "entries", total, "fleets", fleets)


if __name__ == "__main__":
    main()
