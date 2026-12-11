#!/usr/bin/env python3
"""Open this week's roundup URL now and point latest/feed at it.

Rebuilds a thin 'The leader wins' stub into an honest in-progress edition
cloned from the previous Monday's chrome. Merge-only after that.
"""
from __future__ import annotations

import html
import json
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path("/opt/sailing-roundup/app")))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from sailingsa.roundup.live_update import (
        article_from_event_meta,
        default_www_root,
        promote_current_roundup,
        snapshot_last_good,
        weekend_lead_article,
    )
except ImportError:
    from live_update import (  # type: ignore
        article_from_event_meta,
        default_www_root,
        promote_current_roundup,
        snapshot_last_good,
        weekend_lead_article,
    )

ISSUE = "2026-12-14"
SIBLING = "2026-12-07"
USSA = {
    "regatta_id": "2026-12-09-hmyc-ussa-sailing-championships",
    "event_name": "2026 USSA Sailing Championships",
    "start_date": "2026-12-09",
    "end_date": "2026-12-15",
    "club": "HMYC",
    "club_name": "Henley Midmar Yacht Club",
    "host_club_slug": "hmyc",
    "entries": 0,
    "races_sailed": 0,
    "hero_image": {
        "url": "media/2026-12-09-hmyc-ussa-sailing-championships.jpg",
        "caption": "USSA Sailing Championships — Henley Midmar Yacht Club. Photo: Henley Midmar Yacht Club.",
        "credit": "Henley Midmar Yacht Club",
    },
}
MIRROR = {
    "regatta_id": "2026-12-13-ldyc-mirror-nationals",
    "event_name": "Mirror Nationals",
    "start_date": "2026-12-13",
    "end_date": "2026-12-15",
    "club": "LDYC",
    "club_name": "Lake Deneys Yacht Club",
    "host_club_slug": "ldyc",
    "entries": 0,
    "races_sailed": 0,
}


def _extract_chrome(sibling_html: str) -> tuple[str, str]:
    style_end = sibling_html.find("</style>")
    if style_end < 0:
        raise RuntimeError("sibling edition has no CSS")
    # Keep the compact edition-number style that follows the main sheet.
    extra = sibling_html.find("</style>", style_end + 8)
    css = sibling_html[: extra + 8] if extra > style_end else sibling_html[: style_end + 8]
    scripts = []
    idx = 0
    while True:
        start = sibling_html.find("<script", idx)
        if start < 0:
            break
        end = sibling_html.find("</script>", start)
        block = sibling_html[start : end + 9]
        if "application/ld+json" not in block:
            scripts.append(block)
        idx = end + 9
    return css, "".join(scripts)


def _article_html(article: dict, extra_figures: str = "") -> str:
    aid = html.escape(str(article.get("id") or ""), quote=True)
    kind = article.get("type")
    if kind == "feature":
        names = html.escape(str(article.get("editorial_headline") or ""))
        # Linked event names in the edition headline (USSA leads).
        headline = (
            '<a href="/regatta/2026-12-09-hmyc-ussa-sailing-championships">USSA Sailing Championships</a>'
            " and "
            '<a href="/regatta/2026-12-13-ldyc-mirror-nationals">Mirror Nationals</a>'
        )
        paras = []
        for block in article.get("blocks") or []:
            if block.get("type") == "paragraph" and block.get("text"):
                paras.append(block["text"])
        lede = paras[0] if paras else ""
        rest = paras[1:]
        figure = extra_figures
        copy = [f"<p class='lede'>{_linked_lead(lede)}</p>"]
        copy.extend(f"<p>{_linked_lead(p)}</p>" for p in rest)
        return (
            f'<article class="story story-lead edition-lead" id="{aid}">'
            '<header class="story-heading"><h1>Weekly Roundup</h1>'
            f'<h2 class="edition-headline">{headline}</h2>'
            f'<p class="deck">{html.escape(str(article.get("deck") or ""))}</p></header>'
            f"{figure}<div class=\"copy\">{''.join(copy)}</div></article>"
        )
    slug = str(article.get("event_id") or article.get("id") or "")
    club_slug = str(article.get("host_club_slug") or "")
    club_name = str(article.get("club_name") or article.get("club") or "")
    title = str((article.get("week_fact") or {}).get("title") or article.get("headline") or "")
    kicker = str(article.get("kicker") or "REGATTA")
    if "MIRROR" in kicker.upper() or "mirror" in slug:
        kicker_html = (
            '<a href="/class/mirror">MIRROR</a>  ·  '
            f'<a href="/club/{html.escape(club_slug, quote=True)}">{html.escape(article.get("club") or "LDYC")}</a>'
        )
        cls = "story story-classic event-story"
    else:
        kicker_html = (
            'REGATTA  ·  '
            f'<a href="/club/{html.escape(club_slug, quote=True)}">{html.escape(article.get("club") or "HMYC")}</a>'
        )
        cls = "story story-photo-led event-story"
    paras = [
        f"<p>{_linked_event(block.get('text') or '', slug, club_slug, club_name, title)}</p>"
        for block in article.get("blocks") or []
        if block.get("type") == "paragraph"
    ]
    return (
        f'<article class="{cls}" id="{html.escape(slug, quote=True)}">'
        '<header class="story-heading">'
        f'<p class="kicker">{kicker_html}</p>'
        f"<h2><a href=\"/regatta/{html.escape(slug, quote=True)}\">{html.escape(article.get('headline') or title)}</a></h2>"
        f'<p class="deck"><a href="/regatta/{html.escape(slug, quote=True)}">{html.escape(title)}</a>'
        f' @ <a href="/club/{html.escape(club_slug, quote=True)}">{html.escape(club_name)}</a></p>'
        f'<p><a href="/regatta/{html.escape(slug, quote=True)}">{html.escape(title)} · Event page</a></p>'
        "</header>"
        f"{extra_figures}<div class='copy'>{''.join(paras)}</div></article>"
    )


def _linked_lead(text: str) -> str:
    out = html.escape(text)
    repl = [
        (
            "USSA Sailing Championships",
            '<a href="/regatta/2026-12-09-hmyc-ussa-sailing-championships">USSA Sailing Championships</a>',
        ),
        (
            "The 2026 USSA Sailing Championships",
            'The <a href="/regatta/2026-12-09-hmyc-ussa-sailing-championships">2026 USSA Sailing Championships</a>',
        ),
        (
            "Henley Midmar Yacht Club",
            '<a href="/club/hmyc">Henley Midmar Yacht Club</a>',
        ),
        (
            "Mirror Nationals",
            '<a href="/regatta/2026-12-13-ldyc-mirror-nationals">Mirror Nationals</a>',
        ),
        (
            "Lake Deneys Yacht Club",
            '<a href="/club/ldyc">Lake Deneys Yacht Club</a>',
        ),
        (
            "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/",
            '<a href="/sailing-roundup/issues/2026-12-14/">this week’s roundup</a>',
        ),
    ]
    for needle, link in repl:
        out = out.replace(html.escape(needle), link)
    return out


def _linked_event(text: str, slug: str, club_slug: str, club_name: str, title: str) -> str:
    out = html.escape(text)
    if title:
        out = out.replace(html.escape(title), f'<a href="/regatta/{html.escape(slug, quote=True)}">{html.escape(title)}</a>')
    if club_name:
        out = out.replace(
            html.escape(club_name),
            f'<a href="/club/{html.escape(club_slug, quote=True)}">{html.escape(club_name)}</a>',
        )
    out = out.replace(
        html.escape(f"https://sailingsa.co.za/regatta/{slug}"),
        f'<a href="/regatta/{html.escape(slug, quote=True)}">{html.escape(title or slug)}</a>',
    )
    return out


def build_html(css: str, scripts: str, lead: dict, ussa: dict, mirror: dict) -> str:
    ussa_figures = (
        "<div class='photo-set hero-support'><figure data-role='hero'>"
        '<img src="media/2026-12-09-hmyc-ussa-sailing-championships.jpg" '
        'alt="USSA Sailing Championships at Henley Midmar Yacht Club">'
        "<figcaption>USSA Sailing Championships — Henley Midmar Yacht Club. "
        "Photo: Henley Midmar Yacht Club.</figcaption></figure>"
        "<figure><img src=\"media/2026-12-09-hmyc-ussa-sailing-championships-2.jpg\" "
        'alt="USSA Sailing Championships at Henley Midmar">'
        "<figcaption>USSA Sailing Championships at Henley Midmar Yacht Club.</figcaption>"
        "</figure></div>"
    )
    lead_figure = (
        "<figure data-role='hero'>"
        '<img src="media/2026-12-09-hmyc-ussa-sailing-championships.jpg" '
        'alt="USSA Sailing Championships at Henley Midmar Yacht Club">'
        "<figcaption>USSA Sailing Championships — Henley Midmar Yacht Club. "
        "Photo: Henley Midmar Yacht Club.</figcaption></figure>"
    )
    canonical = "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/"
    desc = html.escape(_paragraphs(lead)[0] if _paragraphs(lead) else "Weekly Roundup 9–15 December 2026")
    og_image = "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/media/2026-12-09-hmyc-ussa-sailing-championships.jpg"
    ld = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": "USSA Sailing Championships, Mirror Nationals",
        "datePublished": "2026-12-14",
        "dateModified": date.today().isoformat(),
        "author": {"@type": "Organization", "name": "SailingSA"},
        "image": [og_image],
        "url": canonical,
    }
    head_tail = (
        f'<link rel="canonical" href="{canonical}">'
        '<meta name="robots" content="index, follow">'
        f'<meta name="description" content="{desc}">'
        '<meta property="og:type" content="article">'
        '<meta property="og:site_name" content="SailingSA">'
        '<meta property="og:title" content="USSA Sailing Championships, Mirror Nationals — 2026-12-14">'
        f'<meta property="og:description" content="{desc}">'
        f'<meta property="og:url" content="{canonical}">'
        '<meta name="twitter:card" content="summary_large_image">'
        '<meta name="twitter:title" content="USSA Sailing Championships, Mirror Nationals — 2026-12-14">'
        f'<meta name="twitter:description" content="{desc}">'
        f'<meta property="og:image" content="{og_image}">'
        f'<meta name="twitter:image" content="{og_image}">'
        f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'
        "</head>"
    )
    # css currently ends at </style>; original file starts with <!doctype>...<style>
    title_html = css.replace(
        "Weekly Roundup — 2026-12-07",
        "Weekly Roundup — 2026-12-14",
        1,
    )
    body = (
        '<body class="weekly-roundup-edition"><main class=\'paper\'>'
        "<header class='masthead'><a href='https://sailingsa.co.za/'>"
        "<img class='ssa-logo' src='https://sailingsa.co.za/assets/logos/sailingsa-logo.png' alt='SailingSA'>"
        "</a></header>"
        "<div class='folio'><span>MONDAY 14 DECEMBER 2026</span><span>South Africa</span></div>"
        '<nav class="roundup-issue-nav" aria-label="Adjacent published roundups" data-issue="2026-12-14">'
        '<a class="roundup-nav-newer" data-direction="newer" rel="next" hidden><span>← Newer roundup</span><time></time></a>'
        '<a class="roundup-nav-archive" href="/sailing-roundup/">All editions</a>'
        '<a class="roundup-nav-older" data-direction="older" rel="prev" hidden><span>Older roundup →</span><time></time></a>'
        "</nav><section class='edition-grid'>"
        + _article_html(lead, lead_figure)
        + _article_html(ussa, ussa_figures)
        + _article_html(mirror)
        + "</section></main>"
        + scripts
        + "</body></html>"
    )
    return title_html + head_tail + body


def _paragraphs(article: dict) -> list[str]:
    return [
        str(b.get("text") or "")
        for b in article.get("blocks") or []
        if b.get("type") == "paragraph" and b.get("text")
    ]


def write_issue(www: Path) -> dict:
    dest = www / "issues" / ISSUE
    sibling = www / "issues" / SIBLING / "index.html"
    dest.mkdir(parents=True, exist_ok=True)
    snapshot_last_good(dest, www / ".last-good")
    ussa = article_from_event_meta(ISSUE, USSA, layout="photo-led")
    ussa["hero_image"] = USSA["hero_image"]
    ussa["blocks"] = list(ussa.get("blocks") or []) + [
        {
            "type": "image",
            "url": "media/2026-12-09-hmyc-ussa-sailing-championships.jpg",
            "alt": "USSA Sailing Championships at Henley Midmar Yacht Club",
            "caption": USSA["hero_image"]["caption"],
            "credit": "Henley Midmar Yacht Club",
        },
        {
            "type": "image",
            "url": "media/2026-12-09-hmyc-ussa-sailing-championships-2.jpg",
            "alt": "USSA Sailing Championships at Henley Midmar",
            "caption": "USSA Sailing Championships at Henley Midmar Yacht Club.",
            "credit": "Henley Midmar Yacht Club",
        },
    ]
    mirror = article_from_event_meta(ISSUE, MIRROR, layout="classic")
    lead = weekend_lead_article(ISSUE, [USSA, MIRROR], [ussa, mirror])
    lead["editorial_headline"] = "USSA Sailing Championships, Mirror Nationals"
    lead["hero_image"] = USSA["hero_image"]
    data = {
        "schema_version": "1.0",
        "issue_id": ISSUE,
        "title": "Weekly Roundup",
        "edition_date": ISSUE,
        "status": "live",
        "articles": [lead, ussa, mirror],
    }
    (dest / "issue.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
    cards = [
        {
            "id": ussa["id"],
            "headline": ussa["headline"],
            "deck": ussa["deck"],
            "kicker": ussa["kicker"],
            "image": f"https://sailingsa.co.za/sailing-roundup/issues/{ISSUE}/{USSA['hero_image']['url']}",
            "url": f"issues/{ISSUE}/#{ussa['id']}",
        },
        {
            "id": mirror["id"],
            "headline": mirror["headline"],
            "deck": mirror["deck"],
            "kicker": mirror["kicker"],
            "image": "",
            "url": f"issues/{ISSUE}/#{mirror['id']}",
        },
    ]
    (dest / "cards.json").write_text(json.dumps(cards, indent=2, ensure_ascii=False))
    css, scripts = _extract_chrome(sibling.read_text(encoding="utf-8", errors="replace"))
    html_page = build_html(css, scripts, lead, ussa, mirror)
    (dest / "index.html").write_text(html_page, encoding="utf-8")
    latest = promote_current_roundup(www, today=date(2026, 12, 11))
    return {
        "issue": ISSUE,
        "html_bytes": len(html_page),
        "hrefs": html_page.count("href="),
        "latest": (latest or {}).get("issue_id"),
        "headline": (latest or {}).get("headline"),
    }


def patch_event_rewrite(path: Path) -> bool:
    if not path.exists():
        return False
    backup = path.with_suffix(path.suffix + ".bak_this_week")
    if not backup.exists():
        shutil.copy2(path, backup)
    text = path.read_text(encoding="utf-8")
    original = text
    text = text.replace(
        'return helm or crew or "The leader"',
        'return helm or crew or ""',
        1,
    )
    text = text.replace('"review_status": "rewritten"', '"review_status": "live"')
    needle = "def unique_headline(facts: dict, cluster: dict | None = None) -> str:\n    winner = facts[\"winner\"]\n"
    if needle in text:
        text = text.replace(
            needle,
            "def unique_headline(facts: dict, cluster: dict | None = None) -> str:\n"
            "    winner = facts.get(\"winner\") or \"\"\n"
            "    if not str(winner).strip() or str(winner).strip().lower() in {\"the leader\", \"leader\"}:\n"
            "        title = facts.get(\"title\") or \"Regatta\"\n"
            "        venue = (facts.get(\"club_name\") or facts.get(\"club\") or \"\").replace(\" Yacht Club\", \"\").replace(\" Club\", \"\")\n"
            "        at = f\" at {venue}\" if venue else \"\"\n"
            "        return f\"{title} is live{at}\"\n"
            "    winner = facts[\"winner\"]\n",
            1,
        )
    if text == original:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def main() -> None:
    www = default_www_root()
    result = write_issue(www)
    patched = False
    rewrite = Path("/opt/sailing-roundup/app/event_rewrite.py")
    if rewrite.exists():
        patched = patch_event_rewrite(rewrite)
    result["event_rewrite_patched"] = patched
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
