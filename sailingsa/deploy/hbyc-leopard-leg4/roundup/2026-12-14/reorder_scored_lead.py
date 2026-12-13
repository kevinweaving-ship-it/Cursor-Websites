#!/usr/bin/env python3
"""Lead the Monday edition by most entries among events with named results.

Hero is that event's own photo only. When a later result for the same week
has more entries (and its own photo), order and hero change. Never scrape
another event's photo. Copy of existing stories stays.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ISSUE = "2026-12-14"
WWW = Path("/var/www/sailingsa/sailing-roundup/issues") / ISSUE
ROOT = Path("/opt/sailing-roundup/issues") / ISSUE
PUBLIC = "https://sailingsa.co.za/sailing-roundup"
FAKE_WINNERS = {"", "the leader", "leader", "unknown", "n/a", "tba"}
FEATURE_ID = "sailing-2026-12-14"

TITLES = {
    "2026-12-12-hbyc-leopard-challenge-leg-4": ("Leopard Challenge Leg 4", "/regatta/2026-12-12-hbyc-leopard-challenge-leg-4"),
    "2026-12-09-hmyc-ussa-sailing-championships": ("USSA Sailing Championships", "/regatta/2026-12-09-hmyc-ussa-sailing-championships"),
    "2026-12-13-ldyc-mirror-nationals": ("Mirror Nationals", "/regatta/2026-12-13-ldyc-mirror-nationals"),
}


def _winner(article: dict) -> str:
    facts = article.get("week_fact") or {}
    return str(facts.get("winner") or facts.get("winner_helm") or "").strip()


def has_named_winner(article: dict) -> bool:
    return _winner(article).lower() not in FAKE_WINNERS


def entries_of(article: dict) -> int:
    facts = article.get("week_fact") or {}
    raw = facts.get("entries")
    if raw is None:
        raw = article.get("entries")
    try:
        return int(raw or 0)
    except (TypeError, ValueError):
        return 0


def media_exists(issue_dir: Path, url: str) -> bool:
    url = (url or "").strip()
    if not url:
        return False
    rel = url
    marker = "/sailing-roundup/issues/"
    if marker in url:
        rest = url.split(marker, 1)[1]
        parts = rest.split("/", 1)
        rel = parts[1] if len(parts) > 1 else rest
    elif url.startswith("http"):
        rel = url.rsplit("/", 1)[-1]
    path = Path(rel)
    if path.is_absolute():
        return path.exists()
    return (issue_dir / rel).exists()


def hero_url(article: dict) -> str:
    img = (article.get("hero_image") or {}) or {}
    url = str(img.get("url") or "").strip()
    if url:
        return url
    for block in article.get("blocks") or []:
        if block.get("type") == "image" and block.get("url"):
            return str(block["url"]).strip()
    return ""


def reports(data: dict) -> list[dict]:
    return [a for a in (data.get("articles") or []) if a.get("type") == "regatta_report"]


def ordered_reports(data: dict) -> list[dict]:
    scored = [a for a in reports(data) if has_named_winner(a)]
    rest = [a for a in reports(data) if not has_named_winner(a)]
    scored.sort(key=lambda a: (-entries_of(a), str(a.get("id") or "")))
    return scored + rest


def lead_scored(data: dict, issue_dir: Path) -> dict | None:
    scored = [a for a in ordered_reports(data) if has_named_winner(a)]
    if not scored:
        return None
    top = scored[0]
    if media_exists(issue_dir, hero_url(top)):
        return top
    return None


def title_for(article: dict) -> tuple[str, str]:
    aid = str(article.get("id") or "")
    if aid in TITLES:
        return TITLES[aid]
    facts = article.get("week_fact") or {}
    name = str(facts.get("title") or article.get("event_title") or article.get("headline") or aid)
    href = "/regatta/%s" % aid
    return name, href


def headline_html(ordered: list[dict]) -> str:
    parts = []
    for article in ordered:
        name, href = title_for(article)
        parts.append('<a href="%s">%s</a>' % (href, name))
    if not parts:
        return '<h2 class="edition-headline">Weekly Roundup</h2>'
    if len(parts) == 1:
        text = parts[0]
    elif len(parts) == 2:
        text = "%s and %s" % (parts[0], parts[1])
    else:
        text = "%s, %s and %s" % (parts[0], ", ".join(parts[1:-1]), parts[-1])
    return '<h2 class="edition-headline">%s</h2>' % text


def headline_plain(ordered: list[dict]) -> str:
    names = [title_for(a)[0] for a in ordered]
    if not names:
        return "Weekly Roundup"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return "%s, %s" % (names[0], names[1])
    return "%s, %s, %s" % (names[0], ", ".join(names[1:-1]), names[-1])


def public_image(issue: str, url: str) -> str:
    if not url:
        return ""
    if url.startswith("http"):
        return url
    return "%s/issues/%s/%s" % (PUBLIC, issue, url.lstrip("/"))


def write_cards(ordered: list[dict], issue_dir: Path) -> list[dict]:
    cards = []
    for article in ordered:
        aid = str(article.get("id") or "")
        url = hero_url(article)
        image = public_image(ISSUE, url) if media_exists(issue_dir, url) else ""
        cards.append(
            {
                "id": aid,
                "headline": article.get("headline") or title_for(article)[0],
                "deck": article.get("deck") or "",
                "kicker": article.get("kicker") or "",
                "image": image,
                "url": "issues/%s/#%s" % (ISSUE, aid),
            }
        )
    text = json.dumps(cards, indent=2, ensure_ascii=False) + "\n"
    (issue_dir / "cards.json").write_text(text, encoding="utf-8")
    if ROOT.exists():
        (ROOT / "cards.json").write_text(text, encoding="utf-8")
    return cards


def apply_json(data: dict, issue_dir: Path) -> dict:
    ordered = ordered_reports(data)
    arts = list(data.get("articles") or [])
    feat = next((a for a in arts if str(a.get("id") or "") == FEATURE_ID), None)
    reports_map = {str(a.get("id") or ""): a for a in reports(data)}
    out = []
    if feat:
        feat["editorial_headline"] = headline_plain(ordered)
        lead = lead_scored(data, issue_dir)
        if lead and lead.get("hero_image"):
            feat["hero_image"] = dict(lead["hero_image"])
        elif lead:
            url = hero_url(lead)
            if url:
                feat["hero_image"] = {"url": url, "caption": "", "credit": ""}
        out.append(feat)
    for article in ordered:
        aid = str(article.get("id") or "")
        if aid in reports_map:
            out.append(reports_map[aid])
    seen = {str(a.get("id") or "") for a in out}
    for article in arts:
        aid = str(article.get("id") or "")
        if aid not in seen:
            out.append(article)
    data["articles"] = out
    data["lead_policy"] = (
        "Named results, most entries first. Hero is that event's own photo. "
        "Reorder when a later result this week has more entries."
    )
    return data


def apply_html(html: str, ordered: list[dict]) -> str:
    new_h2 = headline_html(ordered)
    html = re.sub(r'<h2 class="edition-headline">.*?</h2>', new_h2, html, count=1, flags=re.S)
    # Restack event articles after the edition lead: scored-by-entries, then the rest.
    arts = list(re.finditer(r"<article\b.*?</article>", html, re.S))
    if len(arts) < 2:
        return html
    lead = arts[0]
    by_id = {}
    for m in arts[1:]:
        mid = re.search(r'id="([^"]+)"', m.group(0))
        if mid:
            by_id[mid.group(1)] = m.group(0)
    wanted = [str(a.get("id") or "") for a in ordered]
    stacked = [by_id[i] for i in wanted if i in by_id]
    leftover = [by_id[i] for i in by_id if i not in set(wanted)]
    body = "".join(stacked + leftover)
    start = lead.end()
    end = arts[-1].end()
    return html[:start] + body + html[end:]


def promote() -> str:
    sys.path.insert(0, "/opt/sailing-roundup/app")
    try:
        from live_update import promote_current_roundup, default_www_root

        latest = promote_current_roundup(default_www_root())
        return str((latest or {}).get("issue_id") or "")
    except Exception as exc:
        return "promote-failed:%s" % type(exc).__name__


def run(issue_dir: Path | None = None) -> dict:
    issue_dir = Path(issue_dir or WWW)
    json_path = issue_dir / "issue.json"
    html_path = issue_dir / "index.html"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    data = apply_json(data, issue_dir)
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if ROOT.exists():
        (ROOT / "issue.json").write_text(json_path.read_text(encoding="utf-8"), encoding="utf-8")
    ordered = ordered_reports(data)
    html = html_path.read_text(encoding="utf-8", errors="replace")
    html_path.write_text(apply_html(html, ordered), encoding="utf-8")
    latest_html = issue_dir.parent.parent / "latest" / "index.html"
    if latest_html.exists():
        latest_html.write_text(html_path.read_text(encoding="utf-8"), encoding="utf-8")
    cards = write_cards(ordered, issue_dir)
    promoted = promote()
    lead = lead_scored(data, issue_dir)
    return {
        "order": [a.get("id") for a in ordered],
        "entries": {str(a.get("id")): entries_of(a) for a in ordered},
        "lead": (lead or {}).get("id"),
        "cards": [c["id"] for c in cards],
        "promoted": promoted,
    }


def main() -> int:
    result = run()
    print("order", result["order"])
    print("entries", result["entries"])
    print("lead", result["lead"])
    print("cards", result["cards"])
    print("promoted", result["promoted"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
