"""Public-page SEO helpers used by api.py (sailor SSR, titles, Person JSON-LD)."""
from __future__ import annotations

import json
import re
from html import escape as _esc
from typing import Any


def _txt(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        try:
            return str(value.isoformat())[:10]
        except Exception:
            return str(value).strip()
    return str(value).strip()


def _race_count(row: dict) -> int:
    rs = row.get("race_scores")
    if isinstance(rs, list):
        return len([x for x in rs if str(x).strip() not in ("", "None")])
    if isinstance(rs, dict):
        return len(rs)
    if isinstance(rs, str) and rs.strip():
        s = rs.strip()
        if s.startswith("[") or s.startswith("{"):
            try:
                return _race_count({**row, "race_scores": json.loads(s)})
            except Exception:
                pass
        return len([p for p in re.split(r"[,;]+", s) if p.strip()])
    raced = row.get("raced")
    if raced not in (None, ""):
        try:
            n = int(raced)
            return n if n > 0 else 1
        except (TypeError, ValueError):
            return 1
    return 1


def ssr_sailor_results_list(rows: list | None) -> str:
    """Crawler-visible results table. JS still replaces #dev1-er-list on hydrate."""
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    if not rows:
        return '<p class="dev1-er-empty">No results recorded yet.</p>'
    parts = [
        '<table class="dev1-er-ssr">',
        "<caption>Sailing results</caption>",
        "<thead><tr><th>Event</th><th>Date</th><th>Class</th><th>Club</th><th>Rank</th></tr></thead><tbody>",
    ]
    for row in rows:
        ev = _txt(row.get("event_name"))
        rid = _txt(row.get("regatta_id"))
        href = _txt(row.get("class_results_href")) or (f"/regatta/{rid}" if rid else "")
        date = _txt(row.get("start_date") or row.get("end_date") or row.get("regatta_date"))[:10]
        cls = _txt(row.get("class_canonical") or row.get("class_original") or row.get("fleet_label"))
        club = _txt(row.get("club") or row.get("club_fullname"))
        rank = _txt(row.get("rank"))
        ev_html = ev
        if href and ev:
            ev_html = f'<a href="{_esc(href, quote=True)}">{_esc(ev)}</a>'
        elif ev:
            ev_html = _esc(ev)
        parts.append(
            "<tr>"
            f"<td>{ev_html}</td>"
            f"<td>{_esc(date)}</td>"
            f"<td>{_esc(cls)}</td>"
            f"<td>{_esc(club)}</td>"
            f"<td>{_esc(rank)}</td>"
            "</tr>"
        )
    parts.append("</tbody></table>")
    return "".join(parts)


def sailor_seo_meta(
    name: str,
    rows: list | None,
    total_races: int | None = None,
    total_regattas: int | None = None,
) -> tuple[str, str, dict]:
    name = (name or "Sailor").strip() or "Sailor"
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    clubs: list[str] = []
    classes: list[str] = []
    seen_c: set[str] = set()
    seen_k: set[str] = set()
    for row in rows:
        club = _txt(row.get("club") or row.get("club_fullname"))
        cls = _txt(row.get("class_canonical") or row.get("class_original"))
        if club and club.lower() not in seen_c:
            seen_c.add(club.lower())
            clubs.append(club)
        if cls and cls.lower() not in seen_k:
            seen_k.add(cls.lower())
            classes.append(cls)
    n_regattas = int(total_regattas) if total_regattas not in (None, "") else len({_txt(r.get("regatta_id")) or id(r) for r in rows})
    n_races = int(total_races) if total_races not in (None, "") else sum(_race_count(r) for r in rows)
    latest = ""
    if rows:
        def _dk(r: dict) -> str:
            return _txt(r.get("start_date") or r.get("end_date") or r.get("regatta_date"))
        latest = _txt(sorted(rows, key=_dk, reverse=True)[0].get("event_name"))
    title = f"{name} — sailing results | SailingSA"
    # Counts first so a 170-char trim cannot turn 418 races into "400 races".
    lead = name
    if n_races or n_regattas:
        lead = f"{name}: {n_races} races, {n_regattas} regattas"
    bits: list[str] = []
    club_s = ", ".join(clubs[:3])
    class_s = ", ".join(classes[:3])
    if club_s or class_s:
        if club_s and class_s:
            bits.append(f"sails at {club_s} in {class_s}")
        elif club_s:
            bits.append("sails at " + club_s)
        else:
            bits.append("sails " + class_s)
    if latest:
        bits.append(f"Latest event: {latest}")
    if bits:
        desc = lead + ". " + ". ".join(bits) + ". Official SailingSA sailor profile."
    else:
        desc = lead + ". Official SailingSA sailor profile."
    if len(desc) > 170:
        desc = desc[:167].rsplit(" ", 1)[0] + "…"
    extra = {
        "club": clubs[0] if clubs else "",
        "classes": classes,
        "n_regattas": n_regattas,
        "n_races": n_races,
        "latest": latest,
    }
    return title, desc, extra


def person_json_ld(name: str, url: str, desc: str, club: str = "") -> str:
    data: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": name,
        "url": url,
        "description": desc,
    }
    if club:
        data["affiliation"] = {"@type": "SportsOrganization", "name": club, "sport": "Sailing"}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


def strip_site_organization_ld(html: str) -> str:
    """Remove the homepage SportsOrganization (name: SailingSA) JSON-LD block."""
    return re.sub(
        r'<script type="application/ld\+json">\s*\{[^{}]*"name"\s*:\s*"SailingSA"[^{}]*\}\s*</script>',
        "",
        html,
        count=1,
        flags=re.I,
    )
