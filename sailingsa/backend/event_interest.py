"""Event class interest API (Stage 2).

Registered sailors: cookie ``session`` → user_sessions → user_accounts.
Anonymous visitors: cookie-only ``ssa_vid`` (never IP-based public visitor resolver).

Routes are attached via ``register_event_interest_routes(...)``.
This module does **not** patch ``api.py`` — that requires separate approval.
"""

from __future__ import annotations

import html
import re
import secrets
import threading
from typing import Any, Optional
from urllib.parse import quote

import psycopg2.extras
from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from sailingsa.backend.event_interest_schema import apply_schema

PUBLIC_VISITOR_COOKIE = "ssa_vid"
SESSION_COOKIE = "session"
_VISITOR_RE = re.compile(r"^[a-f0-9]{32}$")
_IDENT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")

_SCHEMA_LOCK = threading.Lock()
_SCHEMA_READY = False


class InterestError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _cur(conn):
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


def ensure_schema(conn) -> None:
    """Idempotent schema ensure for disposable/test envs. Safe CREATE IF NOT EXISTS."""
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    with _SCHEMA_LOCK:
        if _SCHEMA_READY:
            return
        apply_schema(conn)
        _SCHEMA_READY = True


def reset_schema_ready_flag() -> None:
    """Test helper only."""
    global _SCHEMA_READY
    _SCHEMA_READY = False


def _token(request: Request) -> str:
    return (request.cookies.get(SESSION_COOKIE) or "").strip()


def session_account(conn, token: str) -> Optional[dict]:
    """Resolve authenticated sailor from session cookie. Never trust client account_id."""
    if not token:
        return None
    cur = _cur(conn)
    try:
        cur.execute(
            """
            SELECT s.account_id, s.sas_id, ua.role
            FROM public.user_sessions s
            JOIN public.user_accounts ua ON ua.account_id = s.account_id
            WHERE s.session_id = %s
              AND s.expires_at > NOW()
              AND COALESCE(s.is_active, true) IS TRUE
              AND COALESCE(ua.is_active, true) IS TRUE
            """,
            (token,),
        )
        row = cur.fetchone()
    finally:
        cur.close()
    if not row:
        return None
    return {
        "account_id": int(row["account_id"]),
        "sas_id": row.get("sas_id"),
        "role": (row.get("role") or "").strip().lower() or "sailor",
    }


def cookie_only_ssa_vid(request: Request) -> tuple[str, bool]:
    """Return (visitor_id, is_new). Cookie value only — never IP fingerprinting."""
    raw = (request.cookies.get(PUBLIC_VISITOR_COOKIE) or "").strip().lower()
    if _VISITOR_RE.fullmatch(raw):
        return raw, False
    return secrets.token_hex(16), True


def _normalize_identifier(value: Any) -> str:
    if not isinstance(value, str):
        raise InterestError(400, "class_identifier is required")
    ident = value.strip().lower()
    if not _IDENT_RE.fullmatch(ident):
        raise InterestError(400, "Invalid class_identifier")
    return ident


def _parse_event_id(value: Any) -> int:
    try:
        eid = int(value)
    except (TypeError, ValueError):
        raise InterestError(400, "Invalid event_id") from None
    if eid <= 0:
        raise InterestError(400, "Invalid event_id")
    return eid


def _event_exists(cur, event_id: int) -> bool:
    cur.execute("SELECT 1 FROM public.events WHERE event_id = %s", (event_id,))
    return cur.fetchone() is not None


def resolve_edition_class(cur, event_id: int, class_identifier: str) -> dict:
    from sailingsa.backend.event_interest_choices import resolve_choice
    row = resolve_choice(cur, event_id, class_identifier)
    if row is None:
        raise InterestError(400, "Choose a permitted class from this event's class list")
    return row


def list_edition_classes(cur, event_id: int) -> list[dict]:
    from sailingsa.backend.event_interest_choices import default_classes
    return default_classes(cur, event_id)


def _rate_limit_write(cur, *, account_id: Optional[int], visitor_id: Optional[str]) -> None:
    if account_id is not None:
        cur.execute(
            """
            SELECT COUNT(*) AS n
            FROM public.event_class_interest_history
            WHERE account_id = %s
              AND created_at > NOW() - INTERVAL '1 minute'
            """,
            (account_id,),
        )
    else:
        cur.execute(
            """
            SELECT COUNT(*) AS n
            FROM public.event_class_interest_history
            WHERE visitor_id = %s
              AND created_at > NOW() - INTERVAL '1 minute'
            """,
            (visitor_id,),
        )
    n = int((cur.fetchone() or {}).get("n") or 0)
    if n >= 30:
        raise InterestError(429, "Too many interest updates; try again shortly")


def interest_snapshot(cur, event_id: int, *, account_id=None, visitor_id=None) -> dict:
    cur.execute(
        """
        SELECT COALESCE(SUM(interested_count), 0)::bigint AS total
        FROM public.event_class_interest_counts
        WHERE event_id = %s
        """,
        (event_id,),
    )
    total = int((cur.fetchone() or {}).get("total") or 0)

    cur.execute(
        """
        SELECT c.class_identifier,
               c.class_id,
               c.interested_count,
               eec.class_display_name,
               cl.logo_path,
               cl.icon_path
        FROM public.event_class_interest_counts c
        LEFT JOIN public.event_edition_classes eec
          ON eec.event_id = c.event_id AND eec.class_identifier = c.class_identifier
        LEFT JOIN public.classes cl ON cl.class_id = c.class_id
        WHERE c.event_id = %s
        ORDER BY c.interested_count DESC, c.class_identifier ASC
        """,
        (event_id,),
    )
    classes = []
    for row in cur.fetchall() or []:
        classes.append(
            {
                "class_identifier": row["class_identifier"],
                "class_display_name": row.get("class_display_name") or row["class_identifier"],
                "class_id": int(row["class_id"]) if row.get("class_id") is not None else None,
                "interested_count": int(row["interested_count"]),
                "logo_path": row.get("logo_path") or row.get("icon_path"),
            }
        )

    sum_classes = sum(c["interested_count"] for c in classes)
    if sum_classes != total:
        # Prefer identity of active rows if views diverge (should not happen).
        cur.execute(
            """
            SELECT COUNT(*)::bigint AS total
            FROM public.event_class_interest
            WHERE event_id = %s AND status = 'active'
            """,
            (event_id,),
        )
        total = int((cur.fetchone() or {}).get("total") or 0)

    mine = None
    if account_id is not None:
        cur.execute(
            """
            SELECT status, class_identifier, class_id
            FROM public.event_class_interest
            WHERE event_id = %s AND account_id = %s
            """,
            (event_id, account_id),
        )
    elif visitor_id:
        cur.execute(
            """
            SELECT status, class_identifier, class_id
            FROM public.event_class_interest
            WHERE event_id = %s AND visitor_id = %s
            """,
            (event_id, visitor_id),
        )
    else:
        cur.execute("SELECT NULL WHERE FALSE")

    row = cur.fetchone()
    if row:
        mine = {
            "status": row["status"],
            "class_identifier": row.get("class_identifier"),
            "class_id": int(row["class_id"]) if row.get("class_id") is not None else None,
            "interested": row["status"] == "active",
        }

    return {
        "event_id": event_id,
        "total_interested": total,
        "classes": classes,
        "mine": mine,
    }


def get_interest(conn, event_id: int, *, account=None, visitor_id=None) -> dict:
    eid = _parse_event_id(event_id)
    cur = _cur(conn)
    try:
        if not _event_exists(cur, eid):
            raise InterestError(404, "Event not found")
        return interest_snapshot(
            cur,
            eid,
            account_id=account["account_id"] if account else None,
            visitor_id=None if account else visitor_id,
        )
    finally:
        cur.close()


def get_interest_batch(conn, event_ids: list[int], *, account=None, visitor_id=None) -> dict:
    cur = _cur(conn)
    try:
        out = {}
        for raw in event_ids:
            eid = _parse_event_id(raw)
            if not _event_exists(cur, eid):
                continue
            out[str(eid)] = interest_snapshot(
                cur,
                eid,
                account_id=account["account_id"] if account else None,
                visitor_id=None if account else visitor_id,
            )
        return {"events": out}
    finally:
        cur.close()


def get_interest_classes(conn, event_id: int) -> dict:
    eid = _parse_event_id(event_id)
    cur = _cur(conn)
    try:
        if not _event_exists(cur, eid):
            raise InterestError(404, "Event not found")
        from sailingsa.backend.event_interest_predefined import predefined_choices
        choices = predefined_choices(cur, eid)
        classes = choices["classes"]
        host_classes = choices["host_classes"]
        other_classes = choices["other_classes"]
        snap = interest_snapshot(cur, eid)
        counts = {c["class_identifier"]: c["interested_count"] for c in snap["classes"]}
        for c in classes + host_classes + other_classes:
            c["interested_count"] = int(counts.get(c["class_identifier"], 0))
        return {
            "event_id": eid,
            "total_interested": snap["total_interested"],
            "classes": classes,
            "host_classes": host_classes,
            "other_classes": other_classes,
            "choice_policy": choices["choice_policy"],
        }
    finally:
        cur.close()


def set_interest(conn, event_id: int, class_identifier: str, *, account=None, visitor_id=None) -> dict:
    eid = _parse_event_id(event_id)
    ident = _normalize_identifier(class_identifier)
    if not account and not (visitor_id and _VISITOR_RE.fullmatch(visitor_id)):
        raise InterestError(401, "Visitor identity required")

    cur = _cur(conn)
    try:
        if not _event_exists(cur, eid):
            raise InterestError(404, "Event not found")
        resolved = resolve_edition_class(cur, eid, ident)
        _rate_limit_write(
            cur,
            account_id=account["account_id"] if account else None,
            visitor_id=None if account else visitor_id,
        )
        cur.execute(
            """
            SELECT interest_id, status, class_identifier, class_id
            FROM public.eci_upsert_interest(
                %s, %s, %s, %s, %s, %s::jsonb
            )
            """,
            (
                eid,
                resolved["class_identifier"],
                account["account_id"] if account else None,
                None if account else visitor_id,
                resolved["class_id"],
                "{}",
            ),
        )
        row = cur.fetchone()
        snap = interest_snapshot(
            cur,
            eid,
            account_id=account["account_id"] if account else None,
            visitor_id=None if account else visitor_id,
        )
        snap["updated"] = {
            "interest_id": int(row["interest_id"]),
            "status": row["status"],
            "class_identifier": row["class_identifier"],
            "class_id": int(row["class_id"]) if row.get("class_id") is not None else None,
        }
        return snap
    finally:
        cur.close()


def withdraw_interest(conn, event_id: int, *, account=None, visitor_id=None) -> dict:
    eid = _parse_event_id(event_id)
    if not account and not (visitor_id and _VISITOR_RE.fullmatch(visitor_id)):
        raise InterestError(401, "Visitor identity required")
    cur = _cur(conn)
    try:
        if not _event_exists(cur, eid):
            raise InterestError(404, "Event not found")
        _rate_limit_write(
            cur,
            account_id=account["account_id"] if account else None,
            visitor_id=None if account else visitor_id,
        )
        if account:
            cur.execute(
                """
                SELECT interest_id FROM public.event_class_interest
                WHERE event_id = %s AND account_id = %s
                """,
                (eid, account["account_id"]),
            )
        else:
            cur.execute(
                """
                SELECT interest_id FROM public.event_class_interest
                WHERE event_id = %s AND visitor_id = %s
                """,
                (eid, visitor_id),
            )
        if not cur.fetchone():
            raise InterestError(404, "No interest to withdraw")

        cur.execute(
            """
            SELECT interest_id, status, class_identifier, class_id
            FROM public.eci_withdraw_interest(%s, %s, %s, %s::jsonb)
            """,
            (
                eid,
                account["account_id"] if account else None,
                None if account else visitor_id,
                "{}",
            ),
        )
        row = cur.fetchone()

        snap = interest_snapshot(
            cur,
            eid,
            account_id=account["account_id"] if account else None,
            visitor_id=None if account else visitor_id,
        )
        snap["updated"] = {
            "interest_id": int(row["interest_id"]),
            "status": row["status"],
            "class_identifier": row.get("class_identifier"),
            "class_id": int(row["class_id"]) if row.get("class_id") is not None else None,
        }
        return snap
    finally:
        cur.close()


def reconcile_on_login(conn, *, account: dict, visitor_id: Optional[str]) -> dict:
    """Move/withdraw visitor interests for this ssa_vid onto the sailor account."""
    if not account:
        raise InterestError(401, "Sign in required")
    if not visitor_id or not _VISITOR_RE.fullmatch(visitor_id):
        return {"reconciled": 0, "visitor_id": None}
    cur = _cur(conn)
    try:
        cur.execute(
            "SELECT public.eci_reconcile_visitor_to_account(%s, %s, %s::jsonb)",
            (visitor_id, account["account_id"], "{}"),
        )
        moved = int(cur.fetchone()["eci_reconcile_visitor_to_account"])
        return {"reconciled": moved, "visitor_id": visitor_id, "account_id": account["account_id"]}
    finally:
        cur.close()


def _is_super_admin(account: Optional[dict]) -> bool:
    if not account:
        return False
    role = str(account.get("role") or "").strip().lower().replace(" ", "_").replace("-", "_")
    return role in ("super_admin", "superadmin")


def _esc(value: Any) -> str:
    return html.escape(html.unescape(str(value or "")), quote=True)


def _name_slug(full_name: str) -> str:
    """Same public sailor slug as api._slug_from_name. Name only, never a SAS id."""
    if not full_name or not isinstance(full_name, str):
        return ""
    s = full_name.strip()
    if "," in s:
        parts = [p.strip() for p in s.split(",", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            s = f"{parts[1]} {parts[0]}"
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^\w\s\-]", "", s)
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    if not s or s.isdigit():
        return ""
    return s


_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,160}$")


def list_active_interest(conn) -> list[dict]:
    """Active rows in public.event_class_interest. Reads the existing store only."""
    cur = _cur(conn)
    try:
        cur.execute(
            """
            SELECT DISTINCT ON (i.interest_id)
              i.interest_id,
              i.class_id,
              i.class_identifier,
              i.created_at AS interest_created_at,
              COALESCE(tap.created_at, i.created_at) AS tapped_at,
              to_char(
                COALESCE(tap.created_at, i.created_at) AT TIME ZONE 'Africa/Johannesburg',
                'FMDD Mon YYYY, HH24:MI'
              ) AS tapped_label,
              to_char(
                first_tap.created_at AT TIME ZONE 'Africa/Johannesburg',
                'FMDD Mon YYYY, HH24:MI'
              ) AS first_label,
              tap.action AS tap_action,
              COALESCE(NULLIF(btrim(eec.class_display_name), ''), i.class_identifier) AS class_name,
              CASE
                WHEN tap.action = 'class_changed'
                 AND tap.from_class_identifier IS DISTINCT FROM i.class_identifier
                THEN COALESCE(
                  NULLIF(btrim(eec_from.class_display_name), ''),
                  NULLIF(btrim(tap.from_class_identifier), '')
                )
              END AS from_class_name,
              e.event_name,
              NULLIF(btrim(e.regatta_id), '') AS regatta_slug,
              COALESCE(
                NULLIF(btrim(p.full_name), ''),
                NULLIF(btrim(ua.full_name), ''),
                NULLIF(btrim(concat_ws(' ', ua.first_name, ua.last_name)), '')
              ) AS person_name,
              NULLIF(btrim(p.full_name), '') AS catalogue_name,
              NULLIF(btrim(ua.first_name), '') AS first_name,
              NULLIF(btrim(ua.last_name), '') AS last_name,
              NULLIF(btrim(ua.sas_id::text), '') AS sas_id,
              NULLIF(btrim(ua.login_method), '') AS login_method,
              NULLIF(btrim(ua.provider_data->>'name'), '') AS provider_name,
              NULLIF(btrim(ua.provider_data->>'id'), '') AS provider_id,
              NULLIF(btrim(ua.provider_data #>> '{picture,data,url}'), '') AS photo_url,
              (ua.account_id IS NOT NULL) AS has_account
            FROM public.event_class_interest i
            JOIN public.events e ON e.event_id = i.event_id
            LEFT JOIN public.user_accounts ua ON ua.account_id = i.account_id
            LEFT JOIN public.sas_id_personal p
              ON ua.sas_id IS NOT NULL
             AND p.sa_sailing_id::text = ua.sas_id::text
            LEFT JOIN public.event_edition_classes eec
              ON eec.event_id = i.event_id
             AND eec.class_identifier = i.class_identifier
            LEFT JOIN LATERAL (
              SELECT h.action, h.created_at, h.from_class_identifier
              FROM public.event_class_interest_history h
              WHERE h.interest_id = i.interest_id
                AND h.action IN ('created', 'class_changed', 'reactivated')
              ORDER BY h.created_at DESC
              LIMIT 1
            ) tap ON TRUE
            LEFT JOIN LATERAL (
              SELECT h.created_at
              FROM public.event_class_interest_history h
              WHERE h.interest_id = i.interest_id
                AND h.action = 'created'
              ORDER BY h.created_at ASC
              LIMIT 1
            ) first_tap ON TRUE
            LEFT JOIN public.event_edition_classes eec_from
              ON eec_from.event_id = i.event_id
             AND eec_from.class_identifier = tap.from_class_identifier
            WHERE i.status = 'active'
            ORDER BY i.interest_id, p.sa_sailing_id NULLS LAST
            """
        )
        rows = list(cur.fetchall() or [])
    finally:
        cur.close()
    rows.sort(key=lambda row: (row.get("tapped_at") is not None, row.get("tapped_at")), reverse=True)
    return rows


_ROSTER_CSS = """
:root{--navy:#08184a;--teal:#0d9488;--bg:#f4f7fb;--card:#ffffff;--line:#dbe3f0;--muted:#334155;--accent:#0284c7}
*{box-sizing:border-box}
html,body{margin:0;width:100%;max-width:100%;overflow-x:hidden}
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--navy);font-size:14px;line-height:1.35}
a{color:var(--accent);text-decoration:none;font-weight:700}
a:hover{text-decoration:underline}
.top{position:sticky;top:0;z-index:5;background:#fff;border-bottom:2px solid var(--navy);padding:10px 12px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between}
.top h1{margin:0;font-size:18px;line-height:1.1;font-weight:800}
.top h1 a{color:inherit;font-weight:800;text-decoration:none}
.top nav{display:flex;gap:10px;flex-wrap:wrap;font-size:13px}
.top nav a[aria-current="page"]{color:var(--navy);text-decoration:underline}
.wrap{max-width:1100px;margin:0 auto;padding:8px;width:100%}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px}
.card h2{margin:0 0 6px;font-size:14px;font-weight:900}
.note{font-size:12px;color:var(--muted);margin:0 0 8px}
.tools{display:flex;gap:8px;align-items:center;margin:0 0 8px}
.tools input{min-height:44px;width:100%;max-width:240px;padding:0 10px;border:2px solid var(--navy);border-radius:8px;font-size:14px;color:var(--navy);background:#fff}
.table-scroll{width:100%;max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
table{width:100%;border-collapse:collapse;font-size:12px;min-width:280px}
th,td{text-align:left;padding:0 6px;border-bottom:1px solid var(--line);vertical-align:middle;color:var(--navy)}
th{font-size:11px;text-transform:uppercase;color:var(--muted);background:#f8fafc;cursor:pointer;padding:8px 6px;font-weight:800}
td a,td span.cell{display:flex;align-items:center;min-height:44px}
td.when .cell{flex-direction:column;align-items:flex-start;justify-content:center;gap:2px}
td.when small{font-size:11px;font-weight:600;color:var(--muted);line-height:1.25}
.fields{margin:0;padding:6px 0;min-width:200px}
.fields div{display:grid;grid-template-columns:84px minmax(0,1fr);gap:2px 8px;padding:3px 0;font-size:12px;line-height:1.3;font-weight:600}
.fields b{font-size:10px;font-weight:800;text-transform:uppercase;color:var(--muted);letter-spacing:.02em}
th.nosort{cursor:default}
tr.row{cursor:pointer}
.err{color:#b91c1c;font-weight:700;font-size:13px}
@media (max-width:1023px){
  .top nav a{min-height:44px;display:inline-flex;align-items:center;padding:0 4px}
  .tools input{max-width:none}
}
@media (min-width:1024px){
  .wrap{padding:16px}
  .top h1{font-size:22px}
}
"""

_ROSTER_NAV = """<header class="top">
  <h1><a href="/traffic">Traffic</a></h1>
  <nav>
    <a href="/traffic/event-interest" aria-current="page">Event Interest</a>
    <a href="/admin/dashboard">Admin</a>
    <a href="/admin/review">Review</a>
    <a href="/">Home</a>
  </nav>
</header>"""

_ROSTER_FORBIDDEN = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Event Interest — SailingSA</title><style>{_ROSTER_CSS}</style></head>
<body>{_ROSTER_NAV}<main class="wrap"><section class="card"><h2>Event Interest</h2>
<p class="note">This page is restricted to super admin access.</p>
<p class="note"><a href="/admin/dashboard">Admin</a> · <a href="/">Home</a></p>
</section></main></body></html>"""

_ROSTER_ERROR = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Event Interest — SailingSA</title><style>{_ROSTER_CSS}</style></head>
<body>{_ROSTER_NAV}<main class="wrap"><section class="card"><h2>Event Interest</h2>
<p class="err">Could not load interest. The traffic page is unchanged.</p>
</section></main></body></html>"""


_TAP_LABEL = {
    "created": "New + Interested",
    "class_changed": "Changed class",
    "reactivated": "Interested again",
}


def _login_label(method: str) -> str:
    key = (method or "").strip().lower()
    return {"facebook": "Facebook", "google": "Google", "email": "Email", "whatsapp": "WhatsApp"}.get(key, method or "")


def _submitted_html(row: dict, class_ident: str, class_name: str) -> str:
    """Every field stored with the tap. The button posts class_identifier; the account fields are the sign-in record."""
    bits = []

    def add(label: str, value: Any, href: str = "") -> None:
        text = "" if value is None else str(value).strip()
        if not text:
            return
        shown = f'<a href="{_esc(href)}">{_esc(text)}</a>' if href else _esc(text)
        bits.append(f"<div><b>{_esc(label)}</b><span>{shown}</span></div>")

    add("Class code", class_ident, f"/class/{class_ident}" if _IDENT_RE.fullmatch(class_ident) else "")
    if class_name and class_name != class_ident:
        add("Class name", class_name)
    if row.get("class_id") is not None:
        add("Class id", row.get("class_id"))
    add("First name", row.get("first_name"))
    add("Last name", row.get("last_name"))
    add("SAS", row.get("sas_id"))
    add("Signed in", _login_label(row.get("login_method") or ""))
    provider_name = (row.get("provider_name") or "").strip()
    person = (row.get("person_name") or "").strip()
    if provider_name and provider_name != person:
        add("Account name", provider_name)
    login = (row.get("login_method") or "").strip().lower()
    if login == "facebook":
        add("Facebook id", row.get("provider_id"))
        photo = (row.get("photo_url") or "").strip()
        if photo.startswith("https://"):
            add("Photo", "Open", photo)
    elif row.get("provider_id"):
        add("Provider id", row.get("provider_id"))
    action = (row.get("tap_action") or "").strip()
    add("Action", _TAP_LABEL.get(action, action))
    if action == "class_changed":
        add("Previous class", row.get("from_class_name"))
    if not bits:
        return '<span class="cell">—</span>'
    return '<div class="fields">' + "".join(bits) + "</div>"


def _roster_html(rows: list[dict]) -> str:
    body_rows = []
    for row in rows:
        catalogue = (row.get("catalogue_name") or "").strip()
        person = (row.get("person_name") or "").strip()
        if not person:
            person = "Signed-in sailor" if row.get("has_account") else "Guest"
        slug_source = catalogue or (person if person not in ("Signed-in sailor", "Guest") else "")
        sailor_slug = _name_slug(slug_source)
        regatta_slug = (row.get("regatta_slug") or "").strip()
        event_href = f"/event/{regatta_slug}" if _SLUG_RE.fullmatch(regatta_slug) else ""
        class_ident = (row.get("class_identifier") or "").strip()
        class_href = f"/class/{class_ident}" if _IDENT_RE.fullmatch(class_ident) else ""
        class_name = (row.get("class_name") or class_ident or "").strip() or class_ident
        event_name = (row.get("event_name") or "").strip() or "Event"
        when = row.get("tapped_at") or row.get("interest_created_at")
        when_key = when.isoformat() if hasattr(when, "isoformat") else ""
        tapped_label = (row.get("tapped_label") or "").strip() or "—"
        first_label = (row.get("first_label") or "").strip()
        when_html = _esc(tapped_label)
        if first_label and first_label != tapped_label:
            when_html += "<small>First tap " + _esc(first_label) + "</small>"
        person_html = (
            f'<a href="/sailor/{_esc(sailor_slug)}">{_esc(person)}</a>'
            if sailor_slug
            else f'<span class="cell">{_esc(person)}</span>'
        )
        event_html = (
            f'<a href="{_esc(event_href)}">{_esc(event_name)}</a>'
            if event_href
            else f'<span class="cell">{_esc(event_name)}</span>'
        )
        class_html = (
            f'<a href="{_esc(class_href)}">{_esc(class_name)}</a>'
            if class_href
            else f'<span class="cell">{_esc(class_name)}</span>'
        )
        submitted = _submitted_html(row, class_ident, class_name)
        search = " ".join(
            [
                person,
                event_name,
                class_name,
                class_ident,
                tapped_label,
                first_label,
                str(row.get("first_name") or ""),
                str(row.get("last_name") or ""),
                str(row.get("sas_id") or ""),
                str(row.get("login_method") or ""),
                str(row.get("tap_action") or ""),
                str(row.get("from_class_name") or ""),
            ]
        ).lower()
        body_rows.append(
            "<tr class=\"row\" data-href=\""
            + _esc(event_href)
            + "\" data-name=\""
            + _esc(person)
            + "\" data-event=\""
            + _esc(event_name)
            + "\" data-class=\""
            + _esc(class_name)
            + "\" data-when=\""
            + _esc(when_key)
            + "\" data-search=\""
            + _esc(search)
            + "\"><td class=\"when\"><span class=\"cell\">"
            + when_html
            + "</span></td><td>"
            + person_html
            + "</td><td>"
            + event_html
            + "</td><td>"
            + class_html
            + "</td><td>"
            + submitted
            + "</td></tr>"
        )
    count = len(rows)
    noun = "person" if count == 1 else "people"
    table = (
        "<div class=\"table-scroll\"><table id=\"roster\"><thead><tr>"
        "<th data-sort=\"when\">When</th><th data-sort=\"name\">Name</th>"
        "<th data-sort=\"event\">Event</th><th data-sort=\"class\">Class</th>"
        "<th class=\"nosort\">Submitted</th>"
        "</tr></thead><tbody>"
        + ("".join(body_rows) or "")
        + "</tbody></table></div>"
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Event Interest — SailingSA</title><style>{_ROSTER_CSS}</style></head>
<body>{_ROSTER_NAV}
<main class="wrap"><section class="card">
  <h2>Who tapped + Interested</h2>
  <p class="note" id="count">{count} {noun}. Active interest. Times are Africa/Johannesburg. Submitted is the class they posted and the account fields stored with that tap.</p>
  <div class="tools"><input type="search" id="q" placeholder="Search name, event, class, SAS" aria-label="Search interest" autocomplete="off"></div>
  {table}
  <p class="note" id="empty" hidden>No matching interest.</p>
</section></main>
<script>
(function(){{
  var q=document.getElementById("q");
  var table=document.getElementById("roster");
  if(!table||!table.tBodies.length) return;
  var params=new URLSearchParams(location.search);
  var sort=params.get("sort")||"when";
  var dir=params.get("dir")==="asc"?"asc":"desc";
  if(q&&params.get("q")) q.value=params.get("q");
  function allRows(){{return Array.prototype.slice.call(table.tBodies[0].rows);}}
  function apply(){{
    var term=(q&&q.value||"").trim().toLowerCase();
    var list=allRows();
    list.sort(function(a,b){{
      var av=(a.getAttribute("data-"+sort)||"").toLowerCase();
      var bv=(b.getAttribute("data-"+sort)||"").toLowerCase();
      if(av<bv) return dir==="asc"?-1:1;
      if(av>bv) return dir==="asc"?1:-1;
      return 0;
    }});
    var shown=0;
    var body=table.tBodies[0];
    list.forEach(function(tr){{
      var hit=!term||(tr.getAttribute("data-search")||"").indexOf(term)!==-1;
      tr.hidden=!hit;
      if(hit){{shown++; body.appendChild(tr);}}
    }});
    var empty=document.getElementById("empty");
    if(empty) empty.hidden=shown!==0||!term;
    var usp=new URLSearchParams();
    if(term) usp.set("q", term);
    if(sort&&sort!=="when") usp.set("sort", sort);
    if(sort==="when"&&dir==="asc") usp.set("dir","asc");
    if(sort!=="when"&&dir==="desc") usp.set("dir","desc");
    history.replaceState(null,"",location.pathname+(usp.toString()?"?"+usp.toString():""));
  }}
  if(q) q.addEventListener("input", apply);
  table.querySelectorAll("th[data-sort]").forEach(function(th){{
    th.addEventListener("click", function(){{
      var key=th.getAttribute("data-sort");
      if(sort===key) dir=dir==="asc"?"desc":"asc";
      else {{sort=key; dir="asc";}}
      apply();
    }});
  }});
  table.addEventListener("click", function(e){{
    if(e.target.closest("a,th")) return;
    var tr=e.target.closest("tr");
    if(!tr) return;
    var href=tr.getAttribute("data-href");
    if(href) location.href=href;
  }});
  apply();
}})();
</script>
</body></html>"""


def register_event_interest_routes(app, get_db_connection, return_db_connection):
    """Attach /api/events/.../interest routes and the admin interest roster."""

    def _emit(payload, status, visitor, is_new):
        response = JSONResponse(payload, status_code=status)
        if is_new:
            response.set_cookie(
                PUBLIC_VISITOR_COOKIE,
                visitor,
                max_age=31536000,
                httponly=True,
                samesite="lax",
                secure=True,
                path="/",
            )
        return response

    def _run(request: Request, handler, *, write: bool = False):
        visitor, is_new = cookie_only_ssa_vid(request)
        request.state.ssa_vid = visitor
        conn = get_db_connection()
        try:
            ensure_schema(conn)
            account = session_account(conn, _token(request))
            # Login reconciliation: when a sailor is signed in and a visitor cookie
            # still owns interests, merge without double-counting.
            if account and visitor:
                try:
                    reconcile_on_login(conn, account=account, visitor_id=visitor)
                except InterestError:
                    pass
            result = handler(conn, account, visitor)
            conn.commit()
            return _emit(result, 200, visitor, is_new)
        except InterestError as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            return _emit({"detail": exc.detail}, exc.status, visitor, is_new)
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            print("[event_interest] request failed", flush=True)
            raise
        finally:
            return_db_connection(conn)

    @app.get("/api/events/interest")
    def events_interest_batch(request: Request):
        raw = (request.query_params.get("ids") or "").strip()

        def handler(conn, account, visitor):
            if not raw:
                raise InterestError(400, "ids query parameter is required")
            ids = []
            for part in raw.split(","):
                part = part.strip()
                if not part:
                    continue
                ids.append(_parse_event_id(part))
            if not ids:
                raise InterestError(400, "ids query parameter is required")
            if len(ids) > 50:
                raise InterestError(400, "Too many event ids")
            return get_interest_batch(conn, ids, account=account, visitor_id=visitor)

        return _run(request, handler)

    @app.get("/api/events/{event_id}/interest")
    def event_interest_get(event_id: int, request: Request):
        def handler(conn, account, visitor):
            return get_interest(conn, event_id, account=account, visitor_id=visitor)

        return _run(request, handler)

    @app.get("/api/events/{event_id}/interest/classes")
    def event_interest_classes(event_id: int, request: Request):
        def handler(conn, account, visitor):
            del account, visitor
            return get_interest_classes(conn, event_id)

        return _run(request, handler)

    @app.post("/api/events/{event_id}/interest")
    async def event_interest_set(event_id: int, request: Request):
        body = {}
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}

        def handler(conn, account, visitor):
            return set_interest(
                conn,
                event_id,
                body.get("class_identifier"),
                account=account,
                visitor_id=visitor,
            )

        return _run(request, handler, write=True)

    @app.post("/api/events/{event_id}/interest/withdraw")
    def event_interest_withdraw(event_id: int, request: Request):
        def handler(conn, account, visitor):
            return withdraw_interest(conn, event_id, account=account, visitor_id=visitor)

        return _run(request, handler, write=True)

    @app.post("/api/events/interest/reconcile")
    def event_interest_reconcile(request: Request):
        def handler(conn, account, visitor):
            if not account:
                raise InterestError(401, "Sign in required")
            return reconcile_on_login(conn, account=account, visitor_id=visitor)

        return _run(request, handler, write=True)

    @app.get("/traffic/event-interest", response_class=HTMLResponse)
    @app.head("/traffic/event-interest")
    @app.get("/traffic/event-interest/", response_class=HTMLResponse)
    @app.head("/traffic/event-interest/")
    def event_interest_roster_page(request: Request):
        """Super-admin list of who tapped + Interested. Same gate as /traffic."""
        token = _token(request)
        if not token:
            return RedirectResponse(
                url="/login.html?returnTo=" + quote("/traffic/event-interest", safe=""),
                status_code=307,
            )
        conn = get_db_connection()
        try:
            account = session_account(conn, token)
            if not _is_super_admin(account):
                return HTMLResponse(_ROSTER_FORBIDDEN, status_code=403, headers={"Cache-Control": "no-store"})
            rows = list_active_interest(conn)
            try:
                conn.rollback()
            except Exception:
                pass
            return HTMLResponse(_roster_html(rows), headers={"Cache-Control": "no-store"})
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            print("[event_interest] roster failed", flush=True)
            return HTMLResponse(_ROSTER_ERROR, status_code=500, headers={"Cache-Control": "no-store"})
        finally:
            return_db_connection(conn)

    return {
        "routes": [
            "GET /api/events/interest",
            "GET /api/events/{event_id}/interest",
            "GET /api/events/{event_id}/interest/classes",
            "POST /api/events/{event_id}/interest",
            "POST /api/events/{event_id}/interest/withdraw",
            "POST /api/events/interest/reconcile",
            "GET /traffic/event-interest",
        ],
        "note": "Call register_event_interest_routes from api.py only after separate approval.",
    }
