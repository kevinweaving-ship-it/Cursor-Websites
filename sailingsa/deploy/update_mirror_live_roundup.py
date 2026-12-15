#!/usr/bin/env python3
"""Patch the live 14 Dec Mirror special after new races.

Hard rule: when Mirror results update (new races / discards), rebuild
https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/ in place.
Keep Day 1 context. Do not duplicate the podium, hero, or lede.
Keep existing photos; add better Day 2 shots if they exist.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ISSUE_ID = "2026-12-14"
RID = "2026-12-13-ldyc-mirror-nationals"
SAST = ZoneInfo("Africa/Johannesburg")
FINAL_AT = datetime(2026, 12, 15, 20, 0, tzinfo=SAST)
WIND_STATE = Path(
    "/var/www/sailingsa/data/regatta-pdfs/2026-12-13-ldyc-mirror-nationals/windsail-572.json"
)
HEADLINE_8 = "Ziptrak Mirror Nationals: Grant Ekermans leads after ten races at Lake Deneys"
DECK_8 = "2026 Mirror Nationals @ Lake Deneys Yacht Club · 13–15 December · Day 3 of 3 · 10 races, 2 discards"
H1_8 = "Mirror Nationals Day 3 Results (15 Dec 2026) – Lake Deneys Yacht Club, Vaal Dam"
EDITION_H2_INNER = (
    '<a href="/sailor/grant-ekermans">Grant Ekermans</a> leads the '
    '<a href="/regatta/2026-12-13-ldyc-mirror-nationals">2026 Mirror Nationals</a> after 10 races'
)
FEED_HEADLINE = "Grant Ekermans leads the 2026 Mirror Nationals after 10 races"
FEED_EXCERPT = (
    "Ten races, two discards, 21 boats. Grant Ekermans leads on 12 from Mark Hawksworth "
    "and Mika Malan on 15. Max Malan is third on 28. Youth Nationals opens Wednesday "
    "at Lake Deneys."
)

EDITION_LEDE = (
    '<p class=\'lede\'>Ten races are in at the <a href="https://www.ziptrak.co.za/">Ziptrak</a> '
    '<a href="/regatta/2026-12-13-ldyc-mirror-nationals">Mirror Nationals</a> at '
    '<a href="/club/ldyc">Lake Deneys Yacht Club</a> — Day 3 of 3, two discards, 21 boats. '
    '<a href="/sailor/grant-ekermans">Grant Ekermans</a> leads on 12 from '
    '<a href="/sailor/mark-hawksworth">Mark Hawksworth</a> and '
    '<a href="/sailor/mika-malan">Mika Malan</a> on 15. The '
    '<a href="/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship">SA Sailing Youth National Championship</a> '
    "starts Wednesday 16 December at the same club.</p>"
)

ARTICLE_HTML = """<article class="story story-photo-led event-story" id="2026-12-13-ldyc-mirror-nationals"><header class="story-heading"><p class="kicker"><a href="/class/mirror">MIRROR</a>  ·  <a href="/club/ldyc">LDYC</a></p><h2><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a>: <a href="/sailor/grant-ekermans">Grant Ekermans</a> leads after ten races at <a href="/club/ldyc">Lake Deneys</a></h2><p class="deck"><a href="/regatta/2026-12-13-ldyc-mirror-nationals">2026 Mirror Nationals</a> @ <a href="/club/ldyc">Lake Deneys Yacht Club</a> · 13–15 December · Day 3 of 3 · 10 races, 2 discards</p><p><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Mirror Nationals · Live Results</a></p></header>
<div class='photo-set hero-support'><figure data-role='hero'><img src="media/2026-12-13-ldyc-mirror-nationals-11.jpg" alt="Mirror fleet on the Vaal Dam, Monday 14 December 2026"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> — Day 2 on the water at <a href="/club/ldyc">Lake Deneys Yacht Club</a>, 14 December 2026. Photo: Johan Van Dyk.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-2.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-3.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-4.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-5.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-6.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-7.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-8.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-9.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-10.jpg" alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"><figcaption><a href="/regatta/2026-12-13-ldyc-mirror-nationals">Ziptrak Mirror Nationals</a> at <a href="/club/ldyc">Lake Deneys Yacht Club</a>.</figcaption></figure><figure data-role='support'><img src="media/2026-12-13-ldyc-mirror-nationals-12.jpg" alt="Mirrors launching at Lake Deneys, Monday 14 December 2026"><figcaption>Day 2 launch at <a href="/club/ldyc">Lake Deneys Yacht Club</a>, 14 December 2026. Photo: Johan Van Dyk.</figcaption></figure></div>
<div class="copy"><p class='lede'>The <a href="https://www.ziptrak.co.za/">Ziptrak</a> <a href="/regatta/2026-12-13-ldyc-mirror-nationals">2026 Mirror Nationals</a> opened Sunday at <a href="/club/ldyc">Lake Deneys Yacht Club</a> with three races and no discard. <a href="/sailor/grant-ekermans">Grant Ekermans</a> (<a href="/club/tsc">TSC</a>) scored 2,1,1 for 4 nett. <a href="/sailor/mark-hawksworth">Mark Hawksworth</a> with <a href="/sailor/mika-malan">Mika Malan</a> (<a href="/club/hmyc">HMYC</a>) sat second on 7. <a href="/sailor/luke-liebrecht">Luke Liebrecht</a> with <a href="/sailor/jordan-van-dyk">Jordan van Dyk</a> (<a href="/club/tsc">TSC</a>) was third on 12.</p><p>Monday added five races and the first discard. Tuesday added races 9 and 10 and a second discard. After ten races Grant leads on 12 from Mark on 15. <a href="/sailor/maximilian-malan">Max Malan</a> is third on 28. The fleet is 21 boats. <a href="https://windsail.co.za/resultsseries.php?sid=572">Windsail sid=572</a>.</p></div>
<h3 class='board-label'>Mirror · 21 entries · 10 races, 2 discards</h3>
<div class='board'><table><thead><tr><th>Rank</th><th>Helm</th><th>Crew</th><th>Club</th><th>Sail No</th><th>Nett</th></tr></thead><tbody>
<tr><td>1st</td><td><a href="/sailor/grant-ekermans">Grant Ekermans</a></td><td>Shamier Abrahams</td><td><a href="/club/tsc">TSC</a></td><td>70846</td><td>12</td></tr>
<tr><td>2nd</td><td><a href="/sailor/mark-hawksworth">Mark Hawksworth</a></td><td><a href="/sailor/mika-malan">Mika Malan</a></td><td><a href="/club/hmyc">HMYC</a></td><td>70415</td><td>15</td></tr>
<tr><td>3rd</td><td><a href="/sailor/maximilian-malan">Max Malan</a></td><td></td><td>Aeollians</td><td>32600</td><td>28</td></tr>
</tbody></table></div>
<h3 class='board-label'>Headline Sponsor</h3>
<p><a href="https://www.ziptrak.co.za/"><img src="/artwork/Sponsor Logo/Ziptrak.svg" alt="Ziptrak" width="160" height="46"></a></p>
</article>"""


def _replace_article(html: str, article_id: str, new_html: str) -> str:
    start = html.find(f'id="{article_id}"')
    if start < 0:
        raise SystemExit(f"article {article_id} not found")
    start = html.rfind("<article", 0, start)
    end = html.find("</article>", start)
    if start < 0 or end < 0:
        raise SystemExit(f"article bounds missing for {article_id}")
    end += len("</article>")
    return html[:start] + new_html + html[end:]


def _patch_edition_lead(html: str) -> str:
    start = html.find('id="sailing-2026-12-14"')
    if start < 0:
        raise SystemExit("edition lead not found")
    start = html.rfind("<article", 0, start)
    end = html.find("</article>", start) + len("</article>")
    lead = html[start:end]
    lead = lead.replace(
        "Mirror Nationals Day 1 Results (13 Dec 2026) – Lake Deneys Yacht Club, Vaal Dam",
        H1_8,
    )
    lead = lead.replace(
        "Mirror Nationals Day 2 Results (14 Dec 2026) – Lake Deneys Yacht Club, Vaal Dam",
        H1_8,
    )
    lead = re.sub(
        r'(<h2 class="edition-headline">)[\s\S]*?(</h2>)',
        r"\1" + EDITION_H2_INNER + r"\2",
        lead,
        count=1,
    )
    lead = lead.replace('<p class="deck">13 December 2026</p>', '<p class="deck">14 December 2026</p>')
    lead = re.sub(
        r"<p class='lede'>[\s\S]*?</p>",
        EDITION_LEDE,
        lead,
        count=1,
    )
    return html[:start] + lead + html[end:]


def patch_html(html: str) -> str:
    html = _patch_edition_lead(html)
    html = _replace_article(html, RID, ARTICLE_HTML)
    html = html.replace(
        "Grant Ekermans leads after three races at Lake Deneys",
        "Grant Ekermans leads after ten races at Lake Deneys",
    )
    html = html.replace(
        "Grant Ekermans leads after eight races at Lake Deneys",
        "Grant Ekermans leads after ten races at Lake Deneys",
    )
    html = html.replace(
        "Mirror Nationals Day 1 Results (13 Dec 2026)",
        "Mirror Nationals Day 3 Results (15 Dec 2026)",
    )
    html = html.replace(
        "Mirror Nationals Day 2 Results (14 Dec 2026)",
        "Mirror Nationals Day 3 Results (15 Dec 2026)",
    )
    html = html.replace(
        "After three races with no discard, Grant Ekermans on Soul Surfer leads the 26-boat Mirror fleet on 4 points. Mark Hawksworth is second on 7, Luke Liebrecht third on 12.",
        "After ten races and two discards, Grant Ekermans leads the 21-boat Mirror fleet on 12 points. Mark Hawksworth is second on 15, Max Malan third on 28.",
    )
    html = html.replace(
        "After eight races and one discard, Grant Ekermans leads the 26-boat Mirror fleet on 11 points. Mark Hawksworth is second on 13, Max Malan third on 26.",
        "After ten races and two discards, Grant Ekermans leads the 21-boat Mirror fleet on 12 points. Mark Hawksworth is second on 15, Max Malan third on 28.",
    )
    html = html.replace(
        "14 December 2026. Ziptrak Mirror Nationals: Grant Ekermans leads after three races at Lake Deneys",
        "14 December 2026. Ziptrak Mirror Nationals: Grant Ekermans leads after ten races at Lake Deneys",
    )
    html = html.replace(
        "14 December 2026. Ziptrak Mirror Nationals: Grant Ekermans leads after eight races at Lake Deneys",
        "14 December 2026. Ziptrak Mirror Nationals: Grant Ekermans leads after ten races at Lake Deneys",
    )
    html = html.replace(
        "Grant Ekermans leads the Ziptrak Mirror Nationals after three races. Mark Hawksworth second, Luke Liebrecht third.",
        "Grant Ekermans leads the Ziptrak Mirror Nationals after ten races. Mark Hawksworth second, Max Malan third.",
    )
    html = html.replace(
        "Grant Ekermans leads the Ziptrak Mirror Nationals after eight races. Mark Hawksworth second, Max Malan third.",
        "Grant Ekermans leads the Ziptrak Mirror Nationals after ten races. Mark Hawksworth second, Max Malan third.",
    )
    return ensure_leopard_hero(html)


LEOPARD_ID = "2026-12-12-hbyc-leopard-challenge-leg-4"
LEOPARD_HERO_SRC = "media/2026-12-12-hbyc-leopard-challenge-leg-4-1st.jpg"
LEOPARD_HERO_HTML = (
    "<div class='photo-set hero-support'><figure data-role='hero'>"
    f'<img src="{LEOPARD_HERO_SRC}" alt="Hayden Miller and Timothy Weaving win '
    'Leopard Challenge Leg 4 at Hout Bay Yacht Club">'
    "<figcaption>Hayden Miller and Timothy Weaving on Let's Boogie — "
    "Leopard Challenge Leg 4, Hout Bay Yacht Club.</figcaption></figure></div>\n"
)


def ensure_leopard_hero(html: str) -> str:
    """Every event story on this issue needs at least one hero image."""
    start = html.find(f'id="{LEOPARD_ID}"')
    if start < 0:
        return html
    a0 = html.rfind("<article", 0, start)
    a1 = html.find("</article>", start)
    if a0 < 0 or a1 < 0:
        raise SystemExit("leopard article bounds missing")
    a1 += len("</article>")
    art = html[a0:a1]
    if LEOPARD_HERO_SRC in art:
        if "photo-set" not in art:
            art = art.replace("</header>", "</header>\n" + LEOPARD_HERO_HTML, 1)
        art = art.replace("story-classic", "story-photo-led", 1)
        return html[:a0] + art + html[a1:]
    if "</header>" not in art:
        raise SystemExit("leopard header missing")
    art = art.replace("</header>", "</header>\n" + LEOPARD_HERO_HTML, 1)
    art = art.replace("story-classic", "story-photo-led", 1)
    return html[:a0] + art + html[a1:]


def result_label() -> str:
    try:
        if json.loads(WIND_STATE.read_text()).get("final"):
            return "Final - Day 3 of 3"
    except Exception:
        pass
    if datetime.now(SAST) >= FINAL_AT:
        return "Final - Day 3 of 3"
    return "Provisional - Day 3 of 3"


def patch_issue(iss: dict) -> dict:
    for art in iss.get("articles") or []:
        aid = art.get("id")
        if aid == "sailing-2026-12-14":
            art["headline"] = "Live Event"
            art["deck"] = "14 December 2026"
            blocks = art.get("blocks") or []
            if len(blocks) >= 2 and blocks[1].get("type") == "paragraph":
                blocks[1]["text"] = (
                    "Ten races are in at Lake Deneys (Day 3 of 3, two discards, 21 boats). "
                    "Grant Ekermans leads on 12 from Mark Hawksworth and Mika Malan on 15. "
                    "Max Malan is third on 28. Youth Nationals opens Wednesday 16 December at Lake Deneys."
                )
            art["blocks"] = blocks
        elif aid == RID:
            art["headline"] = HEADLINE_8
            art["deck"] = DECK_8
            art["races"] = 10
            art["result_status"] = result_label()
            art["hero_image"] = {
                "url": "media/2026-12-13-ldyc-mirror-nationals-11.jpg",
                "caption": "Ziptrak Mirror Nationals — Day 2 on the water at Lake Deneys Yacht Club, 14 December 2026.",
            }
            art["blocks"] = [
                {
                    "type": "paragraph",
                    "text": (
                        "The Ziptrak 2026 Mirror Nationals opened Sunday at LDYC with three races "
                        "and no discard. Grant Ekermans scored 2,1,1 for 4 nett. Mark Hawksworth "
                        "and Mika Malan sat second on 7. Luke Liebrecht and Jordan van Dyk were third on 12."
                    ),
                },
                {
                    "type": "paragraph",
                    "text": (
                        "Monday added five races and the first discard. Tuesday added races 9 and 10 "
                        "and a second discard. After ten races Grant leads on 12 from Mark on 15. "
                        "Max Malan is third on 28. The fleet is 21 boats."
                    ),
                },
                {
                    "type": "results",
                    "source_event_url": f"https://sailingsa.co.za/regatta/{RID}",
                    "columns": ["Pos", "Helm", "Crew", "Club", "Sail No", "Nett"],
                    "rows": [
                        ["1", "Grant Ekermans", "Shamier Abrahams", "TSC", "70846", "12"],
                        ["2", "Mark Hawksworth", "Mika Malan", "HMYC", "70415", "15"],
                        ["3", "Max Malan", "", "Aeollians", "32600", "28"],
                    ],
                    "as_of": "2026-12-15",
                    "status": result_label(),
                },
            ]
    iss["updated_at"] = "2026-12-14"
    return iss


def patch_cards(cards: list) -> list:
    for c in cards:
        if c.get("id") == RID:
            c["headline"] = HEADLINE_8
            c["deck"] = DECK_8
            c["image"] = (
                "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/media/"
                "2026-12-13-ldyc-mirror-nationals-11.jpg"
            )
        elif c.get("id") == LEOPARD_ID:
            c["image"] = (
                "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/"
                + LEOPARD_HERO_SRC
            )
    return cards


def patch_feed(feed: list) -> list:
    if not feed:
        return feed
    item = feed[0]
    if "2026-12-14" not in str(item.get("url") or ""):
        return feed
    item["headline"] = FEED_HEADLINE
    item["excerpt"] = FEED_EXCERPT
    item["date_line"] = "14 December 2026"
    item["image"] = (
        "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/media/"
        "2026-12-13-ldyc-mirror-nationals-11.jpg"
    )
    item["image_caption"] = (
        "Ziptrak Mirror Nationals — Day 2 on the water at Lake Deneys Yacht Club, 14 December 2026."
    )
    return feed


def duplication_errors(html: str) -> list[str]:
    errs = []
    body = html[html.find("<article") :] if "<article" in html else html
    if body.count('src="media/2026-12-13-ldyc-mirror-nationals-hero.jpg"') > 1:
        errs.append("hero.jpg used more than once in articles")
    if html.count("led the provisional standings") > 0:
        errs.append("duplicate podium paragraph still present")
    if html.count("holds 4 nett after a 2,1,1") > 0:
        errs.append("stale Day-1-only lede still present")
    if html.count(">4</td>") >= 1 and "70846" in html:
        # Day 1 nett in the board
        if re.search(r"70846</td><td>4</td>", html.replace("\n", "")):
            errs.append("board still shows Day 1 nett 4")
    if "leads after three races" in html:
        errs.append("headline still says three races")
    if "Day 1 of 3" in html:
        errs.append("deck still says Day 1 of 3")
    if html.count("After ten races Grant leads on 12") > 1:
        errs.append("10-race podium sentence duplicated")
    if "26 entries" in html or "26-boat" in html:
        errs.append("stale 26 entries still present")
    if "8 races, 1 discard" in html:
        errs.append("stale 8-race discard line still present")
    if f'id="{LEOPARD_ID}"' in html and LEOPARD_HERO_SRC not in html:
        errs.append("Leopard story has no hero image")
    paras = re.findall(r"<p[^>]*>([\s\S]*?)</p>", body)
    plain = []
    for p in paras:
        t = re.sub("<[^>]+>", "", p)
        t = re.sub(r"\s+", " ", t).strip()
        if len(t) > 40:
            plain.append(t)
    seen = {}
    for t in plain:
        seen[t] = seen.get(t, 0) + 1
    for t, n in seen.items():
        if n > 1:
            errs.append(f"duplicate paragraph x{n}: {t[:80]}")
    return errs


def copy_day2_photos(issue_root: Path, clips_root: Path) -> None:
    media = issue_root / "media"
    mapping = {
        "mmclip-a7fcbd28f61a.jpg": "2026-12-13-ldyc-mirror-nationals-11.jpg",
        "mmclip-593cc6ce1a79.jpg": "2026-12-13-ldyc-mirror-nationals-12.jpg",
    }
    for src_name, dest_name in mapping.items():
        src = clips_root / src_name
        dest = media / dest_name
        if not src.is_file():
            print("skip missing clip", src)
            continue
        shutil.copy2(src, dest)
        print("copied", dest_name, dest.stat().st_size)


def apply(issue_root: Path, feed_path: Path | None = None, clips_root: Path | None = None) -> list[str]:
    html_path = issue_root / "index.html"
    html = patch_html(html_path.read_text())
    html_path.write_text(html)
    iss_path = issue_root / "issue.json"
    iss = patch_issue(json.loads(iss_path.read_text()))
    iss_path.write_text(json.dumps(iss, indent=2, ensure_ascii=False) + "\n")
    cards_path = issue_root / "cards.json"
    cards = patch_cards(json.loads(cards_path.read_text()))
    cards_path.write_text(json.dumps(cards, indent=2, ensure_ascii=False) + "\n")
    if feed_path and feed_path.is_file():
        feed = patch_feed(json.loads(feed_path.read_text()))
        feed_path.write_text(json.dumps(feed, indent=2, ensure_ascii=False) + "\n")
    if clips_root:
        copy_day2_photos(issue_root, clips_root)
    return duplication_errors(html)


def main() -> None:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--issue-root", type=Path, required=True)
    p.add_argument("--feed", type=Path)
    p.add_argument("--clips", type=Path)
    args = p.parse_args()
    errs = apply(args.issue_root, args.feed, args.clips)
    if errs:
        raise SystemExit("duplication: " + " | ".join(errs))
    print("ok", args.issue_root)


if __name__ == "__main__":
    main()
