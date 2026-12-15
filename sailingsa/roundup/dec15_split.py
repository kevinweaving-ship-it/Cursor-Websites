"""Close the 13–21 Dec special as the 13–15 Mirror weekend; open a dedicated Youth Nationals card."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / "fixtures" / "2026-12-16"
CSS_PATH = ROOT / "templates" / "edition-live-event.css"
LIVE = "https://sailingsa.co.za"
YN_ID = "2026-12-16-ldyc-sa-sailing-youth-national-championship"
YN_URL = f"{LIVE}/regatta/{YN_ID}"
YN_ISSUE = "2026-12-16"
POSTER = "media/2026-sa-sailing-youth-nationals-poster.jpg"
POSTER_ABS = f"{LIVE}/sailing-roundup/issues/{YN_ISSUE}/{POSTER}"
MIRROR_WINDSALL = "https://windsail.co.za/resultsseries.php?sid=572"
CLUB = "/club/ldyc"
YN_HERO_AFTER = "2026-12-16T00:01:00+02:00"
MIRROR_AS_AT = "15 December 2026 at 17:35"
MIRROR_BOARD = ROOT / "fixtures" / "2026-12-15" / "mirror-windsail.json"
HELM_SLUGS = {
    "Grant Ekermans": "grant-ekermans",
    "Mark Hawksworth": "mark-hawksworth",
    "Mika Malan": "mika-malan",
    "Max Malan": "maximilian-malan",
    "Luke Liebrecht": "luke-liebrecht",
    "Jordan van Dyk": "jordan-van-dyk",
    "Gust Funke": "gust-funke",
    "Kai Funke": "kai-funke",
}
CLUB_SLUGS = {
    "TSC": "tsc",
    "HMYC": "hmyc",
    "PYC": "pyc",
    "Point Yacht": "pyc",
    "Point Yacht Club": "pyc",
}

# 2025 Hermanus Youth Nationals podium. Mention only if they are on the 2026 list.
LAST_A = [
    ("Timothy Weaving", "timothy-weaving", "1st Optimist A"),
    ("Ben Henshilwood", "ben-henshilwood", "2nd Optimist A"),
    ("Bazolele Mseswa", "bazolele-mseswa", "3rd Optimist A"),
]
LAST_B = [
    ("Liam Geldenhuys", "liam-geldenhuys", "1st Optimist B"),
    ("Cameron Starke", "cameron-starke", "2nd Optimist B"),
    ("Sebastian Fourie", "sebastian-fourie", "3rd Optimist B"),
]

NAV_JS = r"""<script>
(function () {
  "use strict";
  var navs = Array.from(document.querySelectorAll(".roundup-issue-nav"));
  if (!navs.length) return;
  var issue = navs[0].dataset.issue, older = null, newer = null, gesture = null, navigating = false;
  var excluded = "a,button,input,textarea,select,[contenteditable]:not([contenteditable=false]),[role=button],.board,table,video,audio,iframe";
  function blocked(target) {
    return target instanceof Element && !!target.closest(excluded);
  }
  function selection() { return !!String(window.getSelection ? window.getSelection() : ""); }
  function go(direction) {
    var item = direction === "older" ? older : newer;
    if (!item || navigating) return;
    navigating = true;
    window.location.assign(item.url);
  }
  function validItems(data) {
    var seen = new Set();
    return ((data && data.issues) || []).filter(function (item) {
      if (!item || !/^\d{4}-\d{2}-\d{2}$/.test(item.issue_id || "")) return false;
      if (item.html !== "issues/" + item.issue_id + "/") return false;
      if (seen.has(item.issue_id)) return false;
      seen.add(item.issue_id);
      return true;
    }).map(function (item) {
      return {id:item.issue_id, url:"/sailing-roundup/issues/" + item.issue_id + "/"};
    }).sort(function (a,b) { return b.id.localeCompare(a.id); });
  }
  function paint() {
    navs.forEach(function (nav) {
      [["newer",newer],["older",older]].forEach(function (pair) {
        var link = nav.querySelector("[data-direction=" + pair[0] + "]");
        link.hidden = !pair[1];
        if (!pair[1]) { link.removeAttribute("href"); return; }
        link.href = pair[1].url;
        var date = new Date(pair[1].id + "T12:00:00Z");
        link.querySelector("time").dateTime = pair[1].id;
        link.querySelector("time").textContent = date.toLocaleDateString("en-ZA",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
      });
    });
    document.documentElement.dataset.roundupNavigation = "ready";
  }
  function refresh() {
    return fetch("/sailing-roundup/cards.json", {cache:"no-store"})
      .then(function (response) { if (!response.ok) throw new Error("Edition index unavailable"); return response.json(); })
      .then(function (data) {
        var items = validItems(data), index = items.findIndex(function (item) {return item.id === issue;});
        newer = index > 0 ? items[index-1] : null;
        older = index >= 0 && index+1 < items.length ? items[index+1] : null;
        paint();
      }).catch(function () {
        older = newer = null; paint();
        document.documentElement.dataset.roundupNavigation = "unavailable";
      });
  }
  refresh();
})();
</script>"""


def esc(value: str) -> str:
    return html.escape(str(value or ""), quote=True)


def load_entries() -> dict:
    return json.loads((FIXTURE / "entries.json").read_text(encoding="utf-8"))


def counts(entries: dict | None = None) -> tuple[int, int]:
    data = entries or load_entries()
    return len(data.get("Optimist A") or []), len(data.get("Optimist B") or [])


def entered_names(entries: dict | None = None) -> set[str]:
    data = entries or load_entries()
    names = set()
    for rows in data.values():
        for row in rows:
            names.add(row.get("helm") or "")
    return names


def returning_lines(entries: dict | None = None) -> tuple[list[str], list[str]]:
    names = entered_names(entries)
    a = [p for p in LAST_A if p[0] in names]
    b = [p for p in LAST_B if p[0] in names]
    return a, b


def sailor_link(name: str, slug: str) -> str:
    if slug:
        return f'<a href="/sailor/{esc(slug)}">{esc(name)}</a>'
    return esc(name)


def close_mirror_special(html_text: str) -> str:
    """13–21 SPECIAL becomes the closed 13–15 Mirror weekend. Youth Nationals leaves this edition."""
    out = html_text.replace(
        "SPECIAL · 13–21 DECEMBER 2026",
        "WEEKLY ROUNDUP · 13–15 DECEMBER 2026",
    )
    out = out.replace(
        '<p class="deck">14 December 2026</p>',
        '<p class="deck">15 December 2026</p>',
    )
    out = out.replace(
        "Grant Ekermans and Shamier Abrahams</a> leads the",
        "Grant Ekermans and Shamier Abrahams</a> win the",
    )
    out = out.replace("leads after ten races", "win after ten races")
    out = out.replace("Grant leads on 12", "Grant wins on 12")
    out = out.replace("Mirror Nationals · Live Results", "Mirror Nationals · Final Results")
    out = out.replace(
        "Ziptrak Mirror Nationals — Day 2 on the water at Lake Deneys Yacht Club, 14 December 2026.",
        "Ziptrak Mirror Nationals at Lake Deneys Yacht Club.",
    )
    out = re.sub(
        r" — Day 2 on the water at (<a href=\"/club/ldyc\">Lake Deneys Yacht Club</a>), 14 December 2026\.",
        r" at \1.",
        out,
    )
    out = out.replace(
        'alt="Mirror fleet on the Vaal Dam, Monday 14 December 2026"',
        'alt="Ziptrak Mirror Nationals at Lake Deneys Yacht Club"',
    )
    out = re.sub(
        r" The <a href=\"/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship\">SA Sailing Youth National Championship</a> starts Wednesday 16 December at the same club\.",
        ' Results are Final as at 15 December 2026 at 17:35, checked against <a href="https://windsail.co.za/resultsseries.php?sid=572">Windsail sid=572</a>.',
        out,
        count=1,
    )
    out = re.sub(
        r'<article class="story story-classic event-story" id="2026-12-16-ldyc-sa-sailing-youth-national-championship">[\s\S]*?</article>',
        "",
        out,
        count=1,
    )
    out = out.replace(
        ', {"@type": "SportsEvent", "name": "SA Sailing Youth National Championship follows at the same venue", "sport": "Sailing", "url": "https://sailingsa.co.za/regatta/2026-12-16-ldyc-sa-sailing-youth-national-championship"}',
        "",
    )
    if "WEEKLY ROUNDUP · 13–15 DECEMBER 2026" not in out:
        raise ValueError("folio not closed")
    if 'id="2026-12-16-ldyc-sa-sailing-youth-national-championship"' in out:
        raise ValueError("youth story still in mirror edition")
    return out


def close_mirror_feed_item(item: dict) -> dict:
    row = dict(item)
    row["headline"] = "Grant Ekermans and Shamier Abrahams win the 2026 Mirror Nationals after Day 3"
    row["excerpt"] = (
        "Day 3 of 3 at Lake Deneys: 10 races, two discards, 21 boats. "
        "Grant Ekermans and Shamier Abrahams win on 12 from Mark Hawksworth and Mika Malan on 15. "
        "Max Malan is third on 28. Results are Final as at 15 December 2026 at 17:35."
    )
    row["image_caption"] = "Ziptrak Mirror Nationals at Lake Deneys Yacht Club."
    row["title"] = "Weekly Roundup — 2026-12-15"
    row["source"] = "Weekly Roundup"
    row["category"] = "weekend_roundup"
    row["series"] = "Weekly Roundup"
    row["edition_label"] = "Weekly Roundup"
    row["category_label"] = "Weekly Roundup"
    row["date_line"] = "15 December 2026"
    return row


def youth_excerpt(entries: dict | None = None) -> str:
    a_n, b_n = counts(entries)
    a_ret, b_ret = returning_lines(entries)
    bits = [
        f"Youth Nationals starts soon at Lake Deneys Yacht Club, 16–21 December. "
        f"{a_n} Optimist A and {b_n} Optimist B are entered so far. "
        "More fleets and races will update from Windsail as they land."
    ]
    if a_ret:
        bits.append(
            "Back from last year’s Optimist A podium: "
            + ", ".join(f"{p[0]} ({p[2]})" for p in a_ret)
            + "."
        )
    if b_ret:
        bits.append(
            "Last year’s Optimist B top three — "
            + ", ".join(p[0] for p in b_ret)
            + " — are on the 2026 list, now in Optimist A."
        )
    return " ".join(bits)


def youth_feed_item(entries: dict | None = None) -> dict:
    return {
        "title": "Live Event — Special",
        "headline": "SA Sailing Youth Nationals starts soon at Lake Deneys",
        "url": f"{LIVE}/sailing-roundup/issues/{YN_ISSUE}/",
        "excerpt": youth_excerpt(entries),
        "published_at": "2026-12-16",
        "image": POSTER_ABS,
        "image_caption": "SA Sailing Youth Nationals 2026 at Lake Deneys Yacht Club, 16–21 December. Temporary poster until racing photos land.",
        "image_focus": "50% 12%",
        "source": "Live Event",
        "category": "live_event",
        "pdf": f"{LIVE}/sailing-roundup/issues/{YN_ISSUE}/edition.pdf",
        "series": "Live Event",
        "edition_label": "Special",
        "category_label": "Live Event",
        "date_line": "16–21 December 2026",
        "hero_after": YN_HERO_AFTER,
    }


def youth_cards_issue(entries: dict | None = None) -> dict:
    a_n, b_n = counts(entries)
    return {
        "issue_id": YN_ISSUE,
        "edition_date": YN_ISSUE,
        "html": f"issues/{YN_ISSUE}/",
        "pdf": f"issues/{YN_ISSUE}/edition.pdf",
        "cards": [
            {
                "id": YN_ID,
                "headline": "SA Sailing Youth Nationals starts soon at Lake Deneys",
                "deck": f"2026 SA Sailing Youth National Championship @ Lake Deneys Yacht Club · 16–21 December · {a_n} Optimist A · {b_n} Optimist B so far",
                "kicker": "YOUTH NATIONALS  ·  LDYC",
                "image": POSTER_ABS,
                "url": f"issues/{YN_ISSUE}/#{YN_ID}",
            }
        ],
    }


def _entry_table(label: str, rows: list[dict]) -> str:
    body = []
    for row in rows:
        helm = sailor_link(row.get("helm") or "", row.get("slug") or "")
        body.append(
            "<tr>"
            f"<td>{helm}</td>"
            f"<td>{esc(row.get('club') or '')}</td>"
            f"<td>{esc(row.get('sail') or '')}</td>"
            "</tr>"
        )
    return (
        f"<h3 class='board-label'>{esc(label)} · {len(rows)} entered so far</h3>"
        "<div class='board'><table><thead><tr><th>Helm</th><th>Club</th><th>Sail No</th></tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def youth_edition_html(entries: dict | None = None, css: str | None = None) -> str:
    data = entries or load_entries()
    a_n, b_n = counts(data)
    a_ret, b_ret = returning_lines(data)
    css = css if css is not None else CSS_PATH.read_text(encoding="utf-8")
    a_html = (
        "Back from last year’s Hermanus Optimist A podium: "
        + ", ".join(sailor_link(p[0], p[1]) + f" ({esc(p[2])})" for p in a_ret)
        + "."
        if a_ret
        else ""
    )
    b_html = (
        "Last year’s Optimist B top three — "
        + ", ".join(sailor_link(p[0], p[1]) for p in b_ret)
        + " — are on the 2026 list, now in Optimist A."
        if b_ret
        else ""
    )
    returning = " ".join(p for p in (a_html, b_html) if p)
    excerpt = youth_excerpt(data)
    return f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
<title>SA Sailing Youth Nationals starts soon at Lake Deneys | SailingSA</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,500;0,700;1,500&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap">
<style>{css}</style>
<link rel="canonical" href="{LIVE}/sailing-roundup/issues/{YN_ISSUE}/">
<meta name="robots" content="index, follow">
<meta name="description" content="{esc(excerpt)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="SailingSA">
<meta property="og:title" content="SA Sailing Youth Nationals starts soon at Lake Deneys">
<meta property="og:description" content="{esc(excerpt)}">
<meta property="og:url" content="{LIVE}/sailing-roundup/issues/{YN_ISSUE}/">
<meta property="og:image" content="{POSTER_ABS}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{POSTER_ABS}">
</head>
<body class="weekly-roundup-edition"><main class='paper'>
<header class='masthead'><a href='https://sailingsa.co.za/'><img class='ssa-logo' src='https://sailingsa.co.za/assets/logos/sailingsa-logo.png' alt='SailingSA'></a></header>
<div class='folio'><span>SPECIAL · 16–21 DECEMBER 2026</span><span>South Africa</span></div>
<nav class="roundup-issue-nav" aria-label="Adjacent published roundups" data-issue="{YN_ISSUE}">
<a class="roundup-nav-newer" data-direction="newer" rel="next" hidden><span>← Newer roundup</span><time></time></a>
<a class="roundup-nav-archive" href="/sailing-roundup/">All editions</a>
<a class="roundup-nav-older" data-direction="older" rel="prev" hidden><span>Older roundup →</span><time></time></a>
</nav>
<section class='edition-grid'>
<article class="story story-lead edition-lead" id="sailing-{YN_ISSUE}">
<header class="story-heading">
<h1>2026 SA Sailing Youth National Championship</h1>
<h2 class="edition-headline"><a href="{YN_URL}">SA Sailing Youth Nationals</a> starts soon at <a href="{CLUB}">Lake Deneys</a></h2>
<p class="deck">16–21 December 2026</p>
</header>
<div class='photo-set hero-support hero-poster'><figure data-role='hero'>
<img src="{POSTER}" alt="SA Sailing Youth Nationals 2026 poster, Lake Deneys Yacht Club, 16–21 December" width="843" height="1264">
<figcaption>SA Sailing Youth Nationals 2026 at <a href="{CLUB}">Lake Deneys Yacht Club</a>. Temporary poster until racing photos land from the Youth Nationals WhatsApp.</figcaption>
</figure></div>
<div class="copy"><p class='lede'>Youth Nationals starts soon at <a href="{CLUB}">Lake Deneys Yacht Club</a> — <a href="{YN_URL}">16–21 December</a>. <strong>{a_n} Optimist A</strong> and <strong>{b_n} Optimist B</strong> are entered so far. More fleets and classes will land as Windsail updates, and race scores will follow the same feed.</p>
<p>{returning} Racing has not started.</p></div>
</article>
<article class="story story-classic event-story" id="{YN_ID}">
<header class="story-heading">
<p class="kicker"><a href="{YN_URL}">YOUTH NATIONALS</a>  ·  <a href="{CLUB}">LDYC</a></p>
<h2><a href="{YN_URL}">SA Sailing Youth National Championship</a> at <a href="{CLUB}">Lake Deneys</a></h2>
<p class="deck"><a href="{YN_URL}">2026 SA Sailing Youth National Championship</a> @ <a href="{CLUB}">Lake Deneys Yacht Club</a> · 16–21 December · {a_n} Optimist A · {b_n} Optimist B so far</p>
<p><a href="{YN_URL}">Youth Nationals · Event page</a></p>
</header>
<div class="copy"><p class='lede'>This card is the dedicated Youth Nationals roundup. It stays on the poster hero until photos are pulled from the Youth Nationals WhatsApp. Entry lists and results will refresh from Windsail as further fleets, classes and races are published.</p></div>
{_entry_table("Optimist A", data.get("Optimist A") or [])}
{_entry_table("Optimist B", data.get("Optimist B") or [])}
</article>
</section></main>
{NAV_JS}
</body></html>
"""


def patch_feed(feed: list) -> list:
    closed = None
    rest = []
    for item in feed:
        url = str(item.get("url") or "")
        if YN_ISSUE in url and "12-16" in url:
            continue
        if url.rstrip("/").endswith("2026-12-14"):
            closed = close_mirror_feed_item(item)
            continue
        rest.append(item)
    if closed is None:
        raise ValueError("mirror feed item 2026-12-14 missing")
    # Mirror stays the landing hero until 00:00. YN takes over at 00:01 via hero_after.
    return [closed, youth_feed_item(), *rest]


def patch_cards(cards: dict) -> dict:
    issues = list(cards.get("issues") or [])
    out = []
    for issue in issues:
        if issue.get("issue_id") == YN_ISSUE:
            continue
        if issue.get("issue_id") == "2026-12-14":
            row = dict(issue)
            row["cards"] = [
                c
                for c in (row.get("cards") or [])
                if c.get("id") != YN_ID
            ]
            out.append(row)
            continue
        out.append(issue)
    return {"issues": [youth_cards_issue(), *out]}


def write_artifacts(out_root: Path, feed: list, cards: dict, mirror_html: str) -> dict:
    issue_dir = out_root / "sailing-roundup" / "issues" / YN_ISSUE
    media = issue_dir / "media"
    media.mkdir(parents=True, exist_ok=True)
    poster_src = FIXTURE / "media" / "2026-sa-sailing-youth-nationals-poster.jpg"
    poster_dest = media / poster_src.name
    if poster_src.exists():
        poster_dest.write_bytes(poster_src.read_bytes())
    html_path = issue_dir / "index.html"
    html_path.write_text(youth_edition_html(), encoding="utf-8")
    closed_dir = out_root / "sailing-roundup" / "issues" / "2026-12-14"
    closed_dir.mkdir(parents=True, exist_ok=True)
    closed_html = closed_dir / "index.html"
    closed_html.write_text(close_mirror_special(mirror_html), encoding="utf-8")
    feed_path = out_root / "sailing-roundup" / "feed.json"
    cards_path = out_root / "sailing-roundup" / "cards.json"
    feed_path.write_text(json.dumps(patch_feed(feed), indent=2) + "\n", encoding="utf-8")
    cards_path.write_text(json.dumps(patch_cards(cards), indent=2) + "\n", encoding="utf-8")
    return {
        "youth_html": str(html_path),
        "youth_poster": str(poster_dest),
        "mirror_html": str(closed_html),
        "feed": str(feed_path),
        "cards": str(cards_path),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--feed", default="/tmp/feed.json")
    parser.add_argument("--cards", default="/tmp/cards.json")
    parser.add_argument("--mirror-html", default="/tmp/issue-1214.html")
    parser.add_argument("--out", default=str(ROOT.parents[1] / "artifacts" / "roundup"))
    args = parser.parse_args()
    paths = write_artifacts(
        Path(args.out),
        json.loads(Path(args.feed).read_text(encoding="utf-8")),
        json.loads(Path(args.cards).read_text(encoding="utf-8")),
        Path(args.mirror_html).read_text(encoding="utf-8"),
    )
    for key, path in paths.items():
        print(f"{key}: {path}")
