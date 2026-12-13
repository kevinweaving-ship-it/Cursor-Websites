#!/usr/bin/env python3
"""Google News publication stack for SailingSA.

Google News no longer uses Publisher Center RSS (March 2025). It auto-builds
the publication from crawled pages, favicon, site name, News sitemap, and
NewsArticle markup. This module writes the permanent news section with HTML
links Googlebot-News can crawl, plus NewsMediaOrganization JSON-LD.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

SITE = "https://sailingsa.co.za"
HUB = f"{SITE}/sailing-roundup/"
LOGO = f"{SITE}/assets/logos/sailingsa-logo.png"
FAVICON = f"{SITE}/favicon-48.png"

PUBLISHER = {
    "@type": "NewsMediaOrganization",
    "@id": f"{SITE}/#organization",
    "name": "SailingSA",
    "alternateName": "Sailing SA",
    "url": f"{SITE}/",
    "logo": {"@type": "ImageObject", "url": LOGO},
    "sameAs": [HUB],
}

HOMEPAGE_GRAPH = {
    "@context": "https://schema.org",
    "@graph": [
        PUBLISHER,
        {
            "@type": "WebSite",
            "@id": f"{SITE}/#website",
            "name": "SailingSA",
            "url": f"{SITE}/",
            "publisher": {"@id": f"{SITE}/#organization"},
        },
    ],
}

NEWS_SECTION_RE = re.compile(
    r"<!-- SSA_NEWS_SECTION -->.*?<!-- /SSA_NEWS_SECTION -->",
    re.S,
)


def load_feed(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return []
    return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []


def latest_items(feed: list[dict], limit: int = 12) -> list[dict]:
    out = []
    for row in feed:
        url = str(row.get("url") or "").strip()
        headline = str(row.get("headline") or row.get("title") or "").strip()
        if "/sailing-roundup/issues/" not in url or not headline:
            continue
        if url.startswith("/"):
            url = SITE + url
        out.append(
            {
                "url": url if url.endswith("/") else url + "/",
                "headline": headline,
                "title": str(row.get("title") or headline).strip(),
                "published_at": str(row.get("published_at") or "")[:10],
                "kicker": str(row.get("category_label") or row.get("series") or row.get("source") or "News").strip(),
            }
        )
        if len(out) >= limit:
            break
    return out


def hub_jsonld(items: list[dict]) -> dict:
    newest = items[0]["url"] if items else HUB
    return {
        "@context": "https://schema.org",
        "@graph": [
            PUBLISHER,
            {
                "@type": "CollectionPage",
                "@id": HUB,
                "name": "SailingSA News — Weekly Roundup and Live Event Specials",
                "url": HUB,
                "inLanguage": "en-ZA",
                "isPartOf": {"@id": f"{SITE}/#website"},
                "publisher": {"@id": f"{SITE}/#organization"},
                "mainEntity": {
                    "@type": "ItemList",
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": i + 1,
                            "url": item["url"],
                            "name": item["headline"],
                        }
                        for i, item in enumerate(items)
                    ],
                },
            },
            {
                "@type": "NewsArticle",
                "url": newest,
                "headline": items[0]["headline"] if items else "SailingSA News",
                "publisher": {"@id": f"{SITE}/#organization"},
            },
        ],
    }


def news_article_publisher_block() -> dict:
    return {
        "@type": "NewsArticle",
        "publisher": PUBLISHER,
        "author": {"@type": "Organization", "name": "SailingSA"},
        "isAccessibleForFree": True,
        "inLanguage": "en-ZA",
        "articleSection": "Sailing",
    }


def article_list_html(items: list[dict]) -> str:
    cards = []
    for item in items:
        href = html.escape(item["url"])
        kicker = html.escape(item["kicker"])
        headline = html.escape(item["headline"])
        when = html.escape(item["published_at"])
        cards.append(
            f'<a class="card roundup-archive-card" href="{href}">'
            f'<p class="roundup-archive-kicker">{kicker}'
            f'<span class="roundup-archive-date">{when}</span></p>'
            f"<h2>{headline}</h2></a>"
        )
    return "\n".join(cards)


def news_section_html(items: list[dict]) -> str:
    listing = article_list_html(items)
    return (
        '<!-- SSA_NEWS_SECTION -->'
        f'<div id="roundup-archive-list" class="roundup-archive-list">{listing}</div>'
        "<!-- /SSA_NEWS_SECTION -->"
    )


def inject_news_section(page: str, items: list[dict]) -> str:
    block = news_section_html(items)
    if NEWS_SECTION_RE.search(page):
        return NEWS_SECTION_RE.sub(block, page, count=1)
    if 'id="roundup-archive-list"' in page:
        return re.sub(
            r'<div id="roundup-archive-list" class="roundup-archive-list">.*?</div>',
            block,
            page,
            count=1,
            flags=re.S,
        )
    if "</main>" in page:
        return page.replace("</main>", f"        {block}\n    </main>", 1)
    return page + block


def ensure_hub_head(page: str, items: list[dict]) -> str:
    extras = [
        '<link rel="alternate" type="application/rss+xml" title="SailingSA Weekly Roundup" href="https://sailingsa.co.za/roundups.rss">',
        '<link rel="alternate" type="application/rss+xml" title="SailingSA Regattas and Results" href="https://sailingsa.co.za/regattas.rss">',
        '<link rel="icon" href="/favicon-48.png" sizes="48x48" type="image/png">',
    ]
    for tag in extras:
        href = tag.split('href="', 1)[1].split('"', 1)[0]
        if href in page:
            continue
        if "</head>" in page:
            page = page.replace("</head>", tag + "\n</head>", 1)
    page = page.replace(
        '<link rel="canonical" href="https://sailingsa.co.za/sailing-roundup">',
        '<link rel="canonical" href="https://sailingsa.co.za/sailing-roundup/">',
        1,
    )
    ld = (
        "<!-- SSA_NEWS_LD -->"
        f'<script type="application/ld+json">{json.dumps(hub_jsonld(items), ensure_ascii=False)}</script>'
        "<!-- /SSA_NEWS_LD -->"
    )
    if "SSA_NEWS_LD" in page:
        page = re.sub(r"<!-- SSA_NEWS_LD -->.*?<!-- /SSA_NEWS_LD -->", ld, page, count=1, flags=re.S)
    elif "</head>" in page:
        page = page.replace("</head>", ld + "\n</head>", 1)
    return page


def build_hub(web_root: Path) -> dict:
    hub = web_root / "sailing-roundup" / "index.html"
    feed = load_feed(web_root / "sailing-roundup" / "feed.json")
    items = latest_items(feed)
    page = hub.read_text(encoding="utf-8") if hub.is_file() else _HUB_SHELL
    page = ensure_hub_head(page, items)
    page = inject_news_section(page, items)
    hub.parent.mkdir(parents=True, exist_ok=True)
    hub.write_text(page, encoding="utf-8")
    return {"ok": True, "path": str(hub), "items": len(items), "latest": items[0]["url"] if items else ""}


def ensure_robots(path: Path) -> bool:
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    block = (
        "User-agent: Googlebot-News\n"
        "Allow: /\n"
        "Allow: /sailing-roundup/\n"
        "Allow: /regatta/\n"
        "Sitemap: https://sailingsa.co.za/sitemap-news.xml\n"
    )
    if "User-agent: Googlebot-News" in text:
        return False
    path.write_text(text.rstrip() + "\n\n" + block, encoding="utf-8")
    return True


HOME_NEWS_RE = re.compile(
    r"<!-- SSA_HOME_LIVE_NEWS -->.*?<!-- /SSA_HOME_LIVE_NEWS -->",
    re.S,
)


def homepage_live_news_html(items: list[dict]) -> str:
    links = []
    for item in items[:4]:
        href = html.escape(str(item.get("url") or ""), quote=True)
        headline = html.escape(str(item.get("headline") or item.get("title") or "Sailing news"))
        if not href:
            continue
        links.append(f'<a href="{href}">{headline}</a>')
    if not links:
        return ""
    return (
        "<!-- SSA_HOME_LIVE_NEWS -->"
        f'<p id="ssa-home-live-news">{" · ".join(links)}</p>'
        "<!-- /SSA_HOME_LIVE_NEWS -->"
    )


def inject_homepage_live_news(page: str, items: list[dict]) -> str:
    block = homepage_live_news_html(items)
    if not block:
        return page
    if HOME_NEWS_RE.search(page):
        return HOME_NEWS_RE.sub(block, page, count=1)
    marker = '<div id="landing-dev1-home">'
    start = page.find(marker)
    if start >= 0:
        close = page.find("</div>", start)
        if close > 0:
            return page[: close + 6] + block + page[close + 6 :]
    if "</main>" in page:
        return page.replace("</main>", block + "\n</main>", 1)
    return page + block


def patch_homepage_live_news(path: Path, items: list[dict] | None = None) -> bool:
    if not path.is_file():
        return False
    if items is None:
        web = path.parent
        feed = load_feed(web / "sailing-roundup" / "feed.json")
        items = latest_items(feed, limit=4)
        if items:
            items[0]["headline"] = items[0].get("headline") or items[0].get("title") or "Sailing news"
    text = path.read_text(encoding="utf-8")
    updated = inject_homepage_live_news(text, items or [])
    if updated == text:
        return False
    path.write_text(updated, encoding="utf-8")
    return True


def patch_homepage_jsonld(path: Path) -> bool:
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    new = json.dumps(HOMEPAGE_GRAPH, ensure_ascii=False, separators=(",", ":"))
    updated, n = re.subn(
        r'<script type="application/ld\+json">\s*\{"@context":"https://schema.org","@graph":\[\{"@type":"Organization".*?</script>',
        '<script type="application/ld+json">\n    ' + new + "\n    </script>",
        text,
        count=1,
        flags=re.S,
    )
    if n:
        path.write_text(updated, encoding="utf-8")
        return True
    if '"NewsMediaOrganization"' in text:
        return False
    if "</head>" in text:
        path.write_text(
            text.replace(
                "</head>",
                f'<script type="application/ld+json">{new}</script></head>',
                1,
            ),
            encoding="utf-8",
        )
        return True
    return False


def attach_publisher(obj: dict) -> dict:
    out = dict(obj)
    out["publisher"] = PUBLISHER
    author = out.get("author")
    if isinstance(author, dict) and not author.get("name"):
        out["author"] = {"@type": "Organization", "name": "SailingSA"}
    elif not author:
        out["author"] = {"@type": "Organization", "name": "SailingSA"}
    out.setdefault("isAccessibleForFree", True)
    out.setdefault("inLanguage", "en-ZA")
    return out


_HUB_SHELL = """<!DOCTYPE html>
<html lang="en-US">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Weekly Roundup — SailingSA</title>
    <meta name="description" content="Live South African sailing news, weekly roundups and event results.">
    <meta name="robots" content="index, follow">
    <link rel="canonical" href="https://sailingsa.co.za/sailing-roundup/">
    <meta property="og:type" content="website">
    <meta property="og:site_name" content="SailingSA">
    <meta property="og:title" content="SailingSA News — Weekly Roundup">
    <meta property="og:url" content="https://sailingsa.co.za/sailing-roundup/">
    <link rel="icon" href="/favicon.ico" sizes="any">
    <link rel="stylesheet" href="/css/main.css">
    <link rel="stylesheet" href="/css/gold-header.css">
    <link rel="stylesheet" href="/css/roundup-archive.css?v=ra1">
</head>
<body>
    <!-- SSA_ARCHIVE_SHELL: site-header + feed.json. Do not replace with the Georgia generator. -->
    <header class="site-header">
        <div class="container">
            <a href="/" class="logo js-go-home" id="headerLogoLink" title="Home – clear search and return to sailingsa.co.za">
                <img src="/assets/logos/sailingsa-logo.png" alt="SailingSA Logo">
            </a>
            <div class="header-user-center" id="headerUserCenter"></div>
            <div class="header-auth" id="headerAuth">
                <div id="loggedInStatus" style="display: none;"></div>
                <div id="loginBox" style="display: none;"></div>
            </div>
        </div>
    </header>

    <main class="main-content">
        <div class="container roundup-archive">
            <div class="roundup-archive-head">
                <h1>Weekly Roundup</h1>
                <p class="roundup-archive-status" id="roundup-archive-status"></p>
            </div>
            <input id="roundup-archive-search" class="roundup-archive-search" type="search" placeholder="Search editions" aria-label="Search editions" autocomplete="off">
            <div id="roundup-archive-list" class="roundup-archive-list"></div>
        </div>
    </main>

    <script src="/js/api.js"></script>
    <script src="/js/session.js"></script>
    <script src="/js/roundup-archive.js?v=ra1"></script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Build the Google News publication section")
    ap.add_argument("--web-root", default="/var/www/sailingsa")
    args = ap.parse_args(argv)
    root = Path(args.web_root)
    stats = build_hub(root)
    robots = ensure_robots(root / "robots.txt")
    home = patch_homepage_jsonld(root / "index.html")
    blank = patch_homepage_jsonld(root / "blank.html")
    patch_homepage_live_news(root / "index.html")
    patch_homepage_live_news(root / "blank.html")
    print(
        "NEWS SECTION {n} | latest {u} | robots {r} | home {h}".format(
            n=stats.get("items"),
            u=stats.get("latest"),
            r=robots,
            h=home or blank,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
