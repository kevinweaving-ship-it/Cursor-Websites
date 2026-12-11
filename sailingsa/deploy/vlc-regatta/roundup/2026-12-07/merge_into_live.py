#!/usr/bin/env python3
"""Merge VLC into the published 7 Dec roundup. Keep HYC/MAC copy. Desk-lock stays."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ISSUE = "2026-12-07"
HERE = Path(__file__).resolve().parent
WWW = Path("/var/www/sailingsa/sailing-roundup/issues") / ISSUE
ROOT = Path("/opt/sailing-roundup/issues") / ISSUE
LAST_GOOD = Path("/var/www/sailingsa/sailing-roundup/.last-good") / ISSUE
TZ = ZoneInfo("Africa/Johannesburg")
ARTICLE_ID = "2026-12-05-vlc-regatta"
FEATURE_ID = "sailing-2026-12-07"
VLC_PARA = (
    "Victoria Lake ran the 2026 VLC Regatta the same weekend: 31 boats across "
    "Dabchick, Finn, Optimist and a PY Open fleet, ten races with two discards."
)
HEADLINE_ADD = ' and <a href="/regatta/2026-12-05-vlc-regatta">2026 VLC Regatta</a>'
VLC_URL = "https://sailingsa.co.za/regatta/2026-12-05-vlc-regatta"


def _article() -> dict:
    return json.loads((HERE / "article-2026-12-05-vlc-regatta.json").read_text(encoding="utf-8"))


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
        if not target.exists() or img.stat().st_size > target.stat().st_size:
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
    ids = {str(a.get("id") or a.get("event_id") or "") for a in arts}
    if ARTICLE_ID not in ids:
        arts.append(article)
    else:
        arts = [article if str(a.get("id") or "") == ARTICLE_ID else a for a in arts]
    feat = None
    for a in arts:
        if str(a.get("id") or "") == FEATURE_ID:
            feat = a
            break
    if feat:
        add = spec["feature_additions"]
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
            cards.append(week)
        feat["week_cards"] = cards
        eh = str(feat.get("editorial_headline") or "")
        extra = add.get("editorial_headline_add") or ""
        if extra and extra not in eh:
            feat["editorial_headline"] = (eh + " " + extra).strip() if eh else extra
    data["articles"] = arts
    data["status"] = data.get("status") or "published"
    return data


def _vlc_html() -> str:
    return """<article class="story story-photo-led event-story" id="2026-12-05-vlc-regatta"><header class="story-heading"><p class="kicker"><a href="/class/dabchick">DABCHICK</a> / <a href="/class/finn">FINN</a> / <a href="/class/optimist-a">OPTIMIST</a> / <a href="/class/ilca-7">OPEN</a>  ·  <a href="/club/vlc">VLC</a></p><h2><a href="https://sailingsa.co.za/regatta/2026-12-05-vlc-regatta">2026 VLC Regatta</a>: <a href="/sailor/maximilian-malan">Maximilian Malan</a>, <a href="/sailor/randolph-verheij">Randolph Verheij</a>, <a href="/sailor/matthew-peake">Matthew Peake</a> and <a href="/sailor/leon-de-raay">Leon de Raay</a> take fleets at Germiston</h2><p class="deck"><a href="https://sailingsa.co.za/regatta/2026-12-05-vlc-regatta">2026 VLC Regatta</a> @ <a href="/club/vlc">Victoria Lake Club</a> · 31 entries</p><p><a href="https://sailingsa.co.za/regatta/2026-12-05-vlc-regatta">2026 VLC Regatta · Full Results</a></p></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="media/2026-12-05-vlc-regatta-prizegiving.jpg" alt="Prizegiving after the 2026 VLC Regatta at Victoria Lake Club, Germiston" style="object-fit:contain"><figcaption>Prizegiving after the 2026 VLC Regatta at Victoria Lake Club, Germiston.</figcaption></figure>
<figure><img src="media/2026-12-05-vlc-regatta-open-fleet.jpg" alt="Open and Optimist boats on Victoria Lake" style="object-fit:contain"><figcaption>Open and Optimist boats on Victoria Lake, 5–6 December 2026.</figcaption></figure>
<figure><img src="media/2026-12-05-vlc-regatta-dabchick-finn.jpg" alt="Dabchick 3410 and Finns on Victoria Lake" style="object-fit:contain"><figcaption>Dabchick 3410 and Finns on Victoria Lake.</figcaption></figure>
<figure><img src="media/2026-12-05-vlc-regatta-finn-585.jpg" alt="Finn RSA 585 at the 2026 VLC Regatta" style="object-fit:contain"><figcaption>Finn RSA 585 at the 2026 VLC Regatta.</figcaption></figure></div>
<div class="copy"><p class='lede'><a href="/club/vlc">Victoria Lake Club</a> hosted 31 boats over 5–6 December: <a href="/class/dabchick">Dabchick</a>, <a href="/class/finn">Finn</a>, <a href="/class/optimist-a">Optimist</a> and a PY Open fleet of <a href="/class/ilca-7">ILCA 7</a>, Phantom and Sprog. Ten races, two discards, Appendix A. Results are Provisional as at 6 December 2026 at 18:30.</p>
<p><a href="/sailor/maximilian-malan">Maximilian Malan</a> won Dabchick on 8 from <a href="/sailor/mika-malan">Mika Malan</a> 15, both VLC/Aeolians, then <a href="/sailor/megan-stegen">Megan Stegen</a> of PSC. <a href="/sailor/randolph-verheij">Randolph Verheij</a> of DAC won Finn on 8 with six firsts after discarding two seconds, four clear of <a href="/sailor/peter-funke">Peter Funke</a> of Aeolians. <a href="/sailor/matthew-peake">Matthew Peake</a> of LDYC won Optimist on 15, one point ahead of <a href="/sailor/riley-doel">Riley Doel</a>; <a href="/sailor/jens-funke">Jens Funke</a> of Aeolians was third.</p>
<p><a href="/sailor/leon-de-raay">Leon de Raay</a> of PSC won the Open fleet in an ILCA 7 on 9, from <a href="/sailor/clive-whitburn">Clive Whitburn</a> of VLC 13 and <a href="/sailor/allan-lewthwaite">Allan Lewthwaite</a> of BSC 23. <a href="/sailor/jared-miller">Jared Miller</a> won the Phantoms in that PY mix. More weekend events can still merge into this Monday URL without replacing this copy.</p></div>
<div class='board'><table><thead><tr><th>Fleet</th><th>Winner</th><th>Club</th><th>Nett</th><th>Entries</th></tr></thead><tbody>
<tr><td>Dabchick</td><td><a href="/sailor/maximilian-malan">Maximilian Malan</a></td><td>VLC/Aeolians</td><td>8</td><td>9</td></tr>
<tr><td>Finn</td><td><a href="/sailor/randolph-verheij">Randolph Verheij</a></td><td>DAC</td><td>8</td><td>7</td></tr>
<tr><td>Optimist</td><td><a href="/sailor/matthew-peake">Matthew Peake</a></td><td>LDYC</td><td>15</td><td>6</td></tr>
<tr><td>Open</td><td><a href="/sailor/leon-de-raay">Leon de Raay</a></td><td>PSC</td><td>9</td><td>9</td></tr>
</tbody></table></div></article>
"""


def _patch_html(html: str) -> str:
    if 'id="2026-12-05-vlc-regatta"' in html:
        return html
    needle = "</article>\n</section><nav class=\"roundup-issue-nav\""
    if needle not in html:
        needle = "</article></section><nav class=\"roundup-issue-nav\""
    if needle not in html:
        raise SystemExit("cannot find insert point in roundup HTML")
    html = html.replace(needle, "</article>\n" + _vlc_html() + "</section><nav class=\"roundup-issue-nav\"", 1)
    old_h2 = '<h2 class="edition-headline"><a href="/regatta/2026-12-05-hyc-club-racing">HYC Club Racing</a> and <a href="/regatta/2026-12-06-mac-tsl">MAC TSL</a></h2>'
    new_h2 = '<h2 class="edition-headline"><a href="/regatta/2026-12-05-hyc-club-racing">HYC Club Racing</a> and <a href="/regatta/2026-12-06-mac-tsl">MAC TSL</a>' + HEADLINE_ADD + "</h2>"
    if old_h2 in html:
        html = html.replace(old_h2, new_h2, 1)
    lede_end = "won all three of their matches.</p>"
    extra = (
        lede_end
        + "<p><a href=\"/club/vlc\">Victoria Lake</a> ran the <a href=\"/regatta/2026-12-05-vlc-regatta\">2026 VLC Regatta</a> "
        "the same weekend: 31 boats across Dabchick, Finn, Optimist and a PY Open fleet, ten races with two discards.</p>"
    )
    if VLC_PARA.split(":")[0] not in html and lede_end in html:
        html = html.replace(lede_end, extra, 1)
    return html


def main() -> int:
    if not WWW.exists():
        raise SystemExit("missing live issue dir %s" % WWW)
    html_path = WWW / "index.html"
    json_path = WWW / "issue.json"
    before_html = html_path.read_text(encoding="utf-8", errors="replace")
    before_href = before_html.count("href=")
    before_len = len(before_html)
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
    if "2026-12-05-hyc-club-racing" not in after_html or "2026-12-06-mac-tsl" not in after_html:
        raise SystemExit("refused: HYC/MAC missing after patch")
    if 'id="2026-12-05-vlc-regatta"' not in after_html:
        raise SystemExit("VLC article missing after patch")
    html_path.write_text(after_html, encoding="utf-8")
    (WWW / ".desk-lock").write_text(
        "desk %s\n" % datetime.now(TZ).isoformat(timespec="seconds"), encoding="utf-8"
    )
    print("ok issue", ISSUE)
    print("hrefs", before_href, "->", after_href)
    print("html_bytes", before_len, "->", len(after_html))
    print("media_added", added)
    print("articles", [a.get("id") for a in data.get("articles") or []])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
