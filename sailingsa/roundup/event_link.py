"""Event page ↔ Weekly Roundup URL mapping from cards.json."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROUNDUP_PREFIX = "/sailing-roundup/"


def issues_from_cards(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        issues = payload.get("issues")
        if isinstance(issues, list):
            return [item for item in issues if isinstance(item, dict)]
        if payload.get("issue_id") or payload.get("cards"):
            return [payload]
    return []


def public_roundup_href(card_url: str, issue_id: str, event_id: str) -> str:
    url = str(card_url or "").strip()
    eid = str(event_id or "").strip()
    iid = str(issue_id or "").strip()
    if url.startswith("http://") or url.startswith("https://"):
        parsed = urlparse(url)
        out = parsed.path or ""
        if parsed.query:
            out += "?" + parsed.query
        if parsed.fragment:
            out += "#" + parsed.fragment
        return out or url
    if url:
        if not url.startswith("/"):
            url = ROUNDUP_PREFIX + url.lstrip("/")
        return url
    if iid and eid:
        return f"{ROUNDUP_PREFIX}issues/{iid}/#{eid}"
    if iid:
        return f"{ROUNDUP_PREFIX}issues/{iid}/"
    return ""


def roundup_href_for_event(event_id: str, payload: Any) -> str:
    rid = str(event_id or "").strip()
    if not rid:
        return ""
    for issue in issues_from_cards(payload):
        iid = str(issue.get("issue_id") or "").strip()
        for card in issue.get("cards") or []:
            if not isinstance(card, dict):
                continue
            if str(card.get("id") or "").strip() != rid:
                continue
            href = public_roundup_href(card.get("url") or "", iid, rid)
            if href:
                return href
    return ""


def load_cards_payload(paths: list) -> Any:
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            continue
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
    return None


def event_roundup_anchor_html(event_id: str, payload: Any) -> str:
    href = roundup_href_for_event(event_id, payload)
    if not href:
        return ""
    return (
        f'<a class="action-button" href="{html.escape(href, quote=True)}" '
        f'data-roundup-event-link="1">Weekly Roundup</a>'
    )


def roundup_fill_script(event_id: str) -> str:
    rid = html.escape(str(event_id or ""), quote=True)
    if not rid:
        return ""
    return (
        '<script>(function(){var rid="' + rid + '";'
        "if(!rid)return;"
        'var box=document.querySelector(".action-buttons");'
        'if(!box||box.querySelector("[data-roundup-event-link]"))return;'
        'fetch("/sailing-roundup/cards.json",{cache:"no-store"}).then(function(r){return r.ok?r.json():null;}).then(function(data){'
        "if(!data)return;"
        "var issues=Array.isArray(data)?data:(data.issues||[]);"
        "for(var i=0;i<issues.length;i++){"
        "var cards=issues[i].cards||[];"
        "for(var j=0;j<cards.length;j++){"
        'if(String(cards[j].id||"")!==rid)continue;'
        'var u=String(cards[j].url||"");'
        'if(!u){var hid=String(issues[i].issue_id||"");if(hid)u="issues/"+hid+"/#"+rid;}'
        "if(!u)return;"
        'if(/^https?:/.test(u)){try{var p=new URL(u);u=p.pathname+(p.hash||"");}catch(e){}}'
        'else if(u.charAt(0)!=="/")u="/sailing-roundup/"+u;'
        'var a=document.createElement("a");a.className="action-button";'
        'a.setAttribute("data-roundup-event-link","1");a.href=u;a.textContent="Weekly Roundup";'
        "box.insertBefore(a,box.firstChild);return;"
        "}}})"
        '.catch(function(){});})();</script>'
    )


def event_results_footer_html(name: str, event_url: str) -> str:
    href = str(event_url or "").strip()
    if not href:
        return ""
    label = html.escape((name or "Event").strip() or "Event")
    return (
        f"<p class='board-label'>Event results</p>"
        f"<p><a href='{html.escape(href, quote=True)}'>{label} · Event results</a></p>"
    )
