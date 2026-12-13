#!/usr/bin/env python3
"""Merge Leopard Challenge Leg 4 into the 14 Dec roundup. Keep USSA/Mirror. Do not touch 7 Dec."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ISSUE = "2026-12-14"
HERE = Path(__file__).resolve().parent
WWW = Path("/var/www/sailingsa/sailing-roundup/issues") / ISSUE
ROOT = Path("/opt/sailing-roundup/issues") / ISSUE
LAST_GOOD = Path("/var/www/sailingsa/sailing-roundup/.last-good") / ISSUE
DEC7 = Path("/var/www/sailingsa/sailing-roundup/issues/2026-12-07")
TZ = ZoneInfo("Africa/Johannesburg")
ARTICLE_ID = "2026-12-12-hbyc-leopard-challenge-leg-4"
FEATURE_ID = "sailing-2026-12-14"
DROP_IDS = {"2026-11-29-glyc-sothebys-trophy-2026-2027"}
USSA = "2026-12-09-hmyc-ussa-sailing-championships"
MIRROR = "2026-12-13-ldyc-mirror-nationals"
LEOPARD_HREF = "/regatta/2026-12-12-hbyc-leopard-challenge-leg-4"
HEADLINE_OLD = (
    '<h2 class="edition-headline"><a href="/regatta/2026-12-09-hmyc-ussa-sailing-championships">'
    "USSA Sailing Championships</a> and "
    '<a href="/regatta/2026-12-13-ldyc-mirror-nationals">Mirror Nationals</a></h2>'
)
HEADLINE_NEW = (
    '<h2 class="edition-headline"><a href="/regatta/2026-12-12-hbyc-leopard-challenge-leg-4">'
    "Leopard Challenge Leg 4</a>, "
    '<a href="/regatta/2026-12-09-hmyc-ussa-sailing-championships">USSA Sailing Championships</a> '
    'and <a href="/regatta/2026-12-13-ldyc-mirror-nationals">Mirror Nationals</a></h2>'
)
LEDE_EXTRA = (
    '<p><a href="/sailor/hayden-miller">Hayden Miller</a> and '
    '<a href="/sailor/timothy-weaving">Timothy Weaving</a> won '
    '<a href="/regatta/2026-12-12-hbyc-leopard-challenge-leg-4">Leopard Challenge Leg 4</a> '
    "at <a href=\"/club/hbyc\">Hout Bay</a> in Let's Boogie: seven "
    '<a href="/class/hunter-19">Hunter 19s</a>, four races, no discards.</p>'
)


def _article() -> dict:
    return json.loads((HERE / "article-2026-12-12-hbyc-leopard-challenge-leg-4.json").read_text(encoding="utf-8"))


def _merge_json() -> dict:
    return json.loads((HERE / "merge.json").read_text(encoding="utf-8"))


def _copy_media(dest: Path) -> list[str]:
    src = HERE / "media"
    dest.mkdir(parents=True, exist_ok=True)
    added = []
    if not src.is_dir():
        return added
    for img in src.iterdir():
        if not img.is_file():
            continue
        target = dest / img.name
        if not target.exists() or img.stat().st_size != target.stat().st_size:
            shutil.copy2(img, target)
            added.append(img.name)
    return added


def _snapshot(issue_dir: Path) -> None:
    LAST_GOOD.mkdir(parents=True, exist_ok=True)
    if (issue_dir / "index.html").exists():
        shutil.copy2(issue_dir / "index.html", LAST_GOOD / "index.html")
    if (issue_dir / "issue.json").exists():
        shutil.copy2(issue_dir / "issue.json", LAST_GOOD / "issue.json")
    media = issue_dir / "media"
    if media.is_dir():
        (LAST_GOOD / "media").mkdir(exist_ok=True)
        for img in media.iterdir():
            if img.is_file():
                shutil.copy2(img, LAST_GOOD / "media" / img.name)


def _merge_issue(data: dict, article: dict, spec: dict) -> dict:
    arts = list(data.get("articles") or [])
    arts = [a for a in arts if str(a.get("id") or a.get("event_id") or "") not in DROP_IDS]
    ids = {str(a.get("id") or a.get("event_id") or "") for a in arts}
    if ARTICLE_ID not in ids:
        inserted = False
        out = []
        for a in arts:
            out.append(a)
            if str(a.get("id") or "") == FEATURE_ID and not inserted:
                out.append(article)
                inserted = True
        if not inserted:
            out.append(article)
        arts = out
    else:
        arts = [article if str(a.get("id") or "") == ARTICLE_ID else a for a in arts]
    feat = None
    for a in arts:
        if str(a.get("id") or "") == FEATURE_ID:
            feat = a
            break
    if feat:
        add = spec["feature_additions"]
        if add.get("editorial_headline"):
            feat["editorial_headline"] = add["editorial_headline"]
        blocks = list(feat.get("blocks") or [])
        texts = {str(b.get("text") or "") for b in blocks if b.get("type") == "paragraph"}
        for para in add.get("append_paragraphs") or []:
            if para not in texts:
                blocks.append({"type": "paragraph", "text": para})
        feat["blocks"] = blocks
        sources = list(feat.get("sources") or [])
        for src in add.get("append_sources") or []:
            if src not in sources:
                sources.append(src)
        feat["sources"] = sources
        cards = list(feat.get("week_cards") or [])
        card_ids = {str(c.get("id") or "") for c in cards}
        week = add.get("append_week_card")
        if week and week.get("id") not in card_ids:
            cards.insert(0, week)
        feat["week_cards"] = cards
        hero = article.get("hero_image")
        if hero:
            feat["hero_image"] = dict(hero)
    data["articles"] = arts
    data["status"] = "published"
    return data


def _leopard_html() -> str:
    return """<article class="story story-photo-led event-story" id="2026-12-12-hbyc-leopard-challenge-leg-4"><header class="story-heading"><p class="kicker"><a href="/class/hunter-19">HUNTER 19</a>  ·  <a href="/club/hbyc">HBYC</a></p><h2><a href="https://sailingsa.co.za/regatta/2026-12-12-hbyc-leopard-challenge-leg-4">Leopard Challenge Leg 4 2026 won by Hayden Miller and Timothy Weaving at HBYC</a></h2><p class="deck"><a href="https://sailingsa.co.za/regatta/2026-12-12-hbyc-leopard-challenge-leg-4">2026 Leopard Challenge Leg 4</a> @ <a href="/club/hbyc">Hout Bay Yacht Club</a> · 7 entries</p><p><a href="https://sailingsa.co.za/regatta/2026-12-12-hbyc-leopard-challenge-leg-4">2026 Leopard Challenge Leg 4 · Full Results</a></p></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="media/2026-12-12-hbyc-leopard-challenge-leg-4-1st.jpg" alt="1st Hayden Miller and Timothy Weaving, Let's Boogie, Leopard Challenge Leg 4" style="object-fit:contain"><figcaption>1st: Hayden Miller and Timothy Weaving, Let's Boogie, after winning Leopard Challenge Leg 4 at Hout Bay Yacht Club.</figcaption></figure>
<figure data-role='support'><img src="media/2026-12-12-hbyc-leopard-challenge-leg-4-2nd.jpg" alt="2nd Peter Roeloffze and David Mills, Hyland Storm" style="object-fit:contain"><figcaption>2nd: Peter Roeloffze and David Mills, Hyland Storm.</figcaption></figure>
<figure data-role='support'><img src="media/2026-12-12-hbyc-leopard-challenge-leg-4-3rd.jpg" alt="3rd Robert Dove and Adam Bouwer, Take 3" style="object-fit:contain"><figcaption>3rd: Robert Dove and Adam Bouwer, Take 3.</figcaption></figure></div>
<div class="copy"><p class='lede'>Congratulations to <a href="/sailor/hayden-miller">Hayden Miller</a> and <a href="/sailor/timothy-weaving">Timothy Weaving</a> sailing Let's Boogie, not only for a convincing win of the fourth leg of the Leopard Challenge but for bringing the average age of the fleet down by at least 40 years. Four races, no discards, seven <a href="/class/hunter-19">Hunter 19s</a> at <a href="/club/hbyc">Hout Bay Yacht Club</a> on 12 December. Results are Final as at 12 December 2026 at 17:50.</p>
<p>2nd: <a href="/sailor/peter-roeloffze">Peter Roeloffze</a> and <a href="/sailor/david-mills">David Mills</a> sailing Hyland Storm. 3rd: <a href="/sailor/robert-dove">Robert Dove</a> and Adam Bouwer sailing Take 3.</p></div>
<div class='board'><table><thead><tr><th>Rank</th><th>Boat</th><th>Helm</th><th>Crew</th><th>Nett</th></tr></thead><tbody>
<tr><td>1st</td><td>Let's Boogie</td><td><a href="/sailor/hayden-miller">Hayden Miller</a></td><td><a href="/sailor/timothy-weaving">Timothy Weaving</a></td><td>8</td></tr>
<tr><td>2nd</td><td>Hyland Storm</td><td><a href="/sailor/peter-roeloffze">Peter Roeloffze</a></td><td><a href="/sailor/david-mills">David Mills</a></td><td>10</td></tr>
<tr><td>3rd</td><td>Take 3</td><td><a href="/sailor/robert-dove">Robert Dove</a></td><td>Adam Bouwer</td><td>11</td></tr>
<tr><td>4th</td><td>Artemis</td><td><a href="/sailor/david-gough">David Gough</a></td><td><a href="/sailor/howard-donnelly">Howard Donnelly</a></td><td>16</td></tr>
<tr><td>5th</td><td>Freedom</td><td><a href="/sailor/jendo-ocenasek">Jendo Ocenasek</a></td><td><a href="/sailor/paul-pearce">Paul Pearce</a></td><td>17</td></tr>
<tr><td>6th</td><td>Knot Seanile Yet</td><td><a href="/sailor/paul-moxley">Paul Moxley</a> / <a href="/sailor/mark-preen">Mark Preen</a></td><td>Julia Moxley</td><td>22</td></tr>
<tr><td>7th</td><td>Buboo</td><td><a href="/sailor/dion-de-gruchy">Dion De Gruchy</a></td><td>singlehanded</td><td>28</td></tr>
</tbody></table></div></article>
"""


def _patch_html(html: str) -> str:
    if 'id="2026-12-12-hbyc-leopard-challenge-leg-4"' in html:
        return html
    ussa = html.find('id="%s"' % USSA)
    if ussa < 0:
        raise SystemExit("cannot find USSA article insert point")
    art = html.rfind("<article", 0, ussa)
    if art < 0:
        raise SystemExit("cannot find USSA article start")
    html = html[:art] + _leopard_html() + html[art:]
    if HEADLINE_OLD in html:
        html = html.replace(HEADLINE_OLD, HEADLINE_NEW, 1)
    marker = "and it expands in place as further results for the same week are published.</p>"
    if marker in html and LEDE_EXTRA not in html:
        html = html.replace(marker, marker + LEDE_EXTRA, 1)
    title_old = "<title>Weekly Roundup — 2026-12-14</title>"
    title_new = "<title>Leopard Challenge Leg 4, USSA Sailing Championships, Mirror Nationals — 2026-12-14</title>"
    if title_old in html:
        html = html.replace(title_old, title_new, 1)
    og_old = 'property="og:title" content="USSA Sailing Championships, Mirror Nationals — 2026-12-14"'
    og_new = 'property="og:title" content="Leopard Challenge Leg 4, USSA Sailing Championships, Mirror Nationals — 2026-12-14"'
    if og_old in html:
        html = html.replace(og_old, og_new, 1)
    return html


def _write_cards() -> None:
    hero = (
        "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/media/"
        "2026-12-12-hbyc-leopard-challenge-leg-4-1st.jpg"
    )
    cards = [
        {
            "id": ARTICLE_ID,
            "headline": "Leopard Challenge Leg 4 2026 won by Hayden Miller and Timothy Weaving at HBYC",
            "deck": "HBYC · 7 entries",
            "kicker": "HUNTER 19  ·  HBYC",
            "image": hero,
            "url": "issues/2026-12-14/#%s" % ARTICLE_ID,
        },
        {
            "id": USSA,
            "headline": "2026 USSA Sailing Championships is live at Henley Midmar",
            "deck": "2026 USSA Sailing Championships @ Henley Midmar Yacht Club",
            "kicker": "REGATTA  ·  HMYC",
            "image": "",
            "url": "issues/2026-12-14/#%s" % USSA,
        },
        {
            "id": MIRROR,
            "headline": "Mirror Nationals starts at Lake Deneys",
            "deck": "Mirror Nationals @ Lake Deneys Yacht Club",
            "kicker": "MIRROR  ·  LDYC",
            "image": "",
            "url": "issues/2026-12-14/#%s" % MIRROR,
        },
    ]
    text = json.dumps(cards, indent=2, ensure_ascii=False) + "\n"
    (WWW / "cards.json").write_text(text, encoding="utf-8")
    if ROOT.exists():
        (ROOT / "cards.json").write_text(text, encoding="utf-8")


def _promote() -> str:
    sys.path.insert(0, "/opt/sailing-roundup/app")
    try:
        from live_update import promote_current_roundup, default_www_root
        latest = promote_current_roundup(default_www_root())
        return str((latest or {}).get("issue_id") or "")
    except Exception as exc:
        return "promote-failed:%s" % type(exc).__name__


def main() -> int:
    if not WWW.exists():
        raise SystemExit("missing live issue dir %s" % WWW)
    if not (DEC7 / "index.html").exists():
        raise SystemExit("7 Dec missing — abort")
    dec7_before = (DEC7 / "index.html").stat().st_mtime
    html_path = WWW / "index.html"
    json_path = WWW / "issue.json"
    before_html = html_path.read_text(encoding="utf-8", errors="replace")
    before_href = before_html.count("href=")
    before_len = len(before_html)
    if USSA not in before_html or MIRROR not in before_html:
        raise SystemExit("refused: USSA/Mirror missing before patch")
    _snapshot(WWW)
    added = _copy_media(WWW / "media")
    if ROOT.exists():
        _copy_media(ROOT / "media")
    spec = _merge_json()
    article = _article()
    data = json.loads(json_path.read_text(encoding="utf-8"))
    data = _merge_issue(data, article, spec)
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if ROOT.exists():
        (ROOT / "issue.json").write_text(json_path.read_text(encoding="utf-8"), encoding="utf-8")
    after_html = _patch_html(before_html)
    after_href = after_html.count("href=")
    if after_href < before_href:
        raise SystemExit("refused: hrefs dropped %s -> %s" % (before_href, after_href))
    if USSA not in after_html or MIRROR not in after_html:
        raise SystemExit("refused: USSA/Mirror missing after patch")
    if 'id="%s"' % ARTICLE_ID not in after_html:
        raise SystemExit("Leopard article missing after patch")
    if LEOPARD_HREF not in after_html:
        raise SystemExit("Leopard regatta href missing")
    html_path.write_text(after_html, encoding="utf-8")
    (WWW / ".desk-lock").write_text(
        "desk %s leopard-leg4\n" % datetime.now(TZ).isoformat(timespec="seconds"), encoding="utf-8"
    )
    dec7_after = (DEC7 / "index.html").stat().st_mtime
    if dec7_after != dec7_before:
        raise SystemExit("refused: 7 Dec mtime changed")
    sys.path.insert(0, str(HERE))
    from reorder_scored_lead import run as reorder_scored_lead
    ordered = reorder_scored_lead(WWW)
    print("ok issue", ISSUE)
    print("hrefs", before_href, "->", after_href)
    print("html_bytes", before_len, "->", len(after_html))
    print("media_added", added)
    print("articles", [a.get("id") for a in data.get("articles") or []])
    print("scored_lead", ordered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
