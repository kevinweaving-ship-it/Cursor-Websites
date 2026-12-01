"""Privacy + login security: hide contact/age, rate limits, stop plaintext passwords."""
from __future__ import annotations

import ast
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import json as _json

try:
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    FastAPI = None
    Request = None
    JSONResponse = None
    TestClient = None


class _StubJSONResponse:
    """Stdlib stand-in so extracted helpers work with no FastAPI installed."""

    def __init__(self, content, status_code=200, **kwargs):
        self.status_code = status_code
        self.body = _json.dumps(content).encode("utf-8")
        self.content = content

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
WIPE_SQL = ROOT / "scripts" / "wipe_admin_visible_password.sql"
USERS_ADMIN_JS = ROOT / "js" / "users-admin.js"
FRONTEND_USERS_ADMIN_JS = ROOT / "sailingsa" / "frontend" / "js" / "users-admin.js"


def _api_src() -> str:
    return API_PY.read_text(encoding="utf-8-sig")


def _load_privacy_helpers():
    text = _api_src()
    tree = ast.parse(text, filename="api.py")
    wanted_assign = {
        "_SAILOR_PII_KEYS",
        "_AUTH_LOGIN_LIMIT",
        "_AUTH_LOGIN_WINDOW_S",
        "_AUTH_SEND_LIMIT",
        "_AUTH_SEND_WINDOW_S",
        "_CLAIM_WA_LIMIT",
        "_CLAIM_WA_WINDOW_S",
        "_AUTH_RATE_FRIENDLY",
        "_CLAIM_WA_FRIENDLY",
        "_AUTH_RATE_HITS",
        "_AUTH_RATE_LOCK",
    }
    wanted_fn = {
        "_auth_rate_prune_locked",
        "_auth_rate_count",
        "_auth_rate_add",
        "_auth_rate_keys",
        "_auth_rate_blocked",
        "_auth_rate_note_keys",
        "_auth_rate_429",
        "_redact_sailor_pii",
        "_viewer_may_see_sailor_pii",
        "_role_is_admin",
        "_normalize_account_role",
        "_session_role_is_club_admin",
        "_session_is_standings_privileged",
        "_get_client_ip",
    }
    chunks = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if any(n in wanted_assign for n in names):
                chunks.append(ast.get_source_segment(text, node))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in wanted_fn:
            chunks.append(ast.get_source_segment(text, node))
    src = "\n\n".join(c for c in chunks if c)
    ns = {
        "time": time,
        "deque": __import__("collections").deque,
        "threading": __import__("threading"),
        "json": _json,
        "JSONResponse": JSONResponse if callable(JSONResponse) else _StubJSONResponse,
        "Request": Request,
        "Optional": object,
    }
    exec(compile(src, "api.py:privacy_login", "exec"), ns, ns)
    ns.setdefault("_get_session_role", lambda request: None)
    ns.setdefault("_get_session_sas_id", lambda request: None)
    ns.setdefault("_session_admin_club_id", lambda request: None)
    ns.setdefault("_club_codes_for_id", lambda cid: set())
    if not callable(ns.get("_auth_rate_429")):
        friendly = ns.get("_AUTH_RATE_FRIENDLY") or "Too many attempts. Please try again in 15 minutes."

        def _auth_rate_429(message=None):
            payload = {"success": False, "ok": False, "error": message or friendly}
            jr = ns.get("JSONResponse")
            if callable(jr):
                return jr(payload, status_code=429)
            return _StubJSONResponse(payload, status_code=429)

        ns["_auth_rate_429"] = _auth_rate_429
    ns["_AUTH_RATE_HITS"].clear()
    return ns


class PrivacySourceTests(unittest.TestCase):
    def test_jsmit6_alias_gone(self):
        src = _api_src()
        self.assertNotIn("jsmit6", src)
        self.assertNotIn('{"jsmit6": "4701"}', src)

    def test_no_admin_visible_password_writes(self):
        src = _api_src()
        self.assertNotIn("SET admin_visible_password", src)
        self.assertNotIn("admin_visible_password = %s", src)
        self.assertNotIn("admin_visible_password = EXCLUDED", src)
        self.assertNotIn("ADD COLUMN IF NOT EXISTS admin_visible_password", src)
        self.assertIn("def _remember_admin_password", src)
        chunk = src.split("def _remember_admin_password", 1)[1].split("\n\n@", 1)[0]
        self.assertIn("return", chunk)
        self.assertNotIn("cur.execute", chunk)

    def test_wipe_script_is_opt_in(self):
        self.assertTrue(WIPE_SQL.is_file())
        text = WIPE_SQL.read_text(encoding="utf-8")
        self.assertIn("UPDATE user_accounts SET admin_visible_password = NULL", text)
        self.assertIn("NOT run by deploy", text)

    def test_login_does_not_set_httponly_session_cookie(self):
        src = _api_src()
        login = src.split('async def login(request: Request):', 1)[1].split("@app.get(\"/auth/logout\")", 1)[0]
        before_remember = login.split("if remember_raw:", 1)[0]
        self.assertNotIn('key="session"', before_remember)
        self.assertNotIn("httponly=True", before_remember)
        self.assertNotIn("set_cookie", before_remember)
        self.assertIn('"session": session_token', login)

    def test_session_query_param_still_supported(self):
        src = _api_src()
        self.assertIn('request.query_params.get("session")', src)
        self.assertIn("cookie or ?session=", src)

    def test_me_account_still_returns_owner_contact(self):
        src = _api_src()
        me = src.split("def api_me_account(request: Request):", 1)[1].split("@app.post(\"/api/me/account\")", 1)[0]
        self.assertIn('"email": str(row.get("email")', me)
        self.assertIn('"whatsapp": wa', me)
        self.assertIn('"date_of_birth": dob', me)

    def test_sailor_endpoint_redacts_for_guests(self):
        src = _api_src()
        fn = src.split("def api_sailor_details", 1)[1].split("@app.get(\"/api/standings\")", 1)[0]
        self.assertIn("_viewer_may_see_sailor_pii", fn)
        self.assertIn("_redact_sailor_pii", fn)

    def test_standings_db_drops_age_for_public(self):
        src = _api_src()
        fn = src.split("def api_standings_db", 1)[1].split("# =====", 1)[0]
        self.assertIn("_session_is_standings_privileged", fn)
        self.assertIn("r.pop('age', None)", fn)
        self.assertIn("'year_of_birth': row.get('year_of_birth')", fn)

    def test_claim_whatsapp_on_file_and_rate_limit(self):
        src = _api_src()
        fn = src.split("async def api_claim_whatsapp_send_code", 1)[1].split("@app.post(\"/api/claim/whatsapp/verify-code\")", 1)[0]
        self.assertIn("_CLAIM_WA_LIMIT", fn)
        self.assertIn("claimwa:ip:", fn)
        self.assertIn("claimwa:num:", fn)
        self.assertIn("claimwa:sas:", fn)
        self.assertIn("phone_primary", fn)
        self.assertIn("does not match the number on file", fn)

    def test_admin_ui_shows_dash(self):
        src = _api_src()
        self.assertIn('readonly value=\\"—\\"', src)
        for path in (USERS_ADMIN_JS, FRONTEND_USERS_ADMIN_JS):
            text = path.read_text(encoding="utf-8")
            self.assertIn('readonly value="—"', text)
            self.assertIn("vis.value = '—'", text)


class RedactAndRateTests(unittest.TestCase):
    def setUp(self):
        self.ns = _load_privacy_helpers()
        self.ns["_AUTH_RATE_HITS"].clear()

    def test_redact_nulls_contact_and_age_keeps_yob(self):
        out = self.ns["_redact_sailor_pii"](
            {
                "sa_id": "15737",
                "email": "a@b.c",
                "phone_primary": "0820000000",
                "whatsapp": "0820000000",
                "age": 17,
                "date_of_birth": "2009-01-01",
                "year_of_birth": 2009,
                "name": "Jane",
            }
        )
        self.assertIsNone(out["email"])
        self.assertIsNone(out["phone_primary"])
        self.assertIsNone(out["whatsapp"])
        self.assertIsNone(out["age"])
        self.assertIsNone(out["date_of_birth"])
        self.assertEqual(out["year_of_birth"], 2009)
        self.assertEqual(out["name"], "Jane")

    def test_owner_and_admin_see_pii(self):
        ns = self.ns

        def fake_role(req):
            return getattr(req, "role", None)

        def fake_sas(req):
            return getattr(req, "sas", None)

        def fake_club_admin(req):
            return ns["_normalize_account_role"](getattr(req, "role", None)) in (
                "club_admin",
                "clubadmin",
                "club_manager",
            )

        with patch.dict(
            ns,
            {
                "_get_session_role": fake_role,
                "_get_session_sas_id": fake_sas,
                "_session_role_is_club_admin": fake_club_admin,
                "_session_admin_club_id": lambda req: 9,
                "_club_codes_for_id": lambda cid: {"zvyc"},
            },
        ):
            guest = SimpleNamespace(role=None, sas=None)
            owner = SimpleNamespace(role="sailor", sas="15737")
            admin = SimpleNamespace(role="admin", sas="1")
            club = SimpleNamespace(role="club_admin", sas="99")
            self.assertFalse(ns["_viewer_may_see_sailor_pii"](guest, "15737", "zvyc"))
            self.assertTrue(ns["_viewer_may_see_sailor_pii"](owner, "15737", "zvyc"))
            self.assertTrue(ns["_viewer_may_see_sailor_pii"](admin, "15737", "other"))
            self.assertTrue(ns["_viewer_may_see_sailor_pii"](club, "15737", "ZVYC"))
            self.assertFalse(ns["_viewer_may_see_sailor_pii"](club, "15737", "ryc"))

    def test_five_failures_then_429(self):
        keys = self.ns["_auth_rate_keys"]("login", "1.2.3.4", "4701")
        limit = self.ns["_AUTH_LOGIN_LIMIT"]
        window = self.ns["_AUTH_LOGIN_WINDOW_S"]
        for _ in range(limit):
            self.assertFalse(self.ns["_auth_rate_blocked"](keys, limit, window))
            self.ns["_auth_rate_note_keys"](keys, window)
        self.assertTrue(self.ns["_auth_rate_blocked"](keys, limit, window))
        resp = self.ns["_auth_rate_429"]()
        self.assertEqual(resp.status_code, 429)
        self.assertIn("15 minutes", resp.body.decode("utf-8"))

    def test_auth_rate_429_when_jsonresponse_is_none(self):
        self.ns["JSONResponse"] = None
        resp = self.ns["_auth_rate_429"]()
        self.assertEqual(resp.status_code, 429)
        self.assertIn("15 minutes", resp.body.decode("utf-8"))
        self.assertIn("Too many attempts", resp.body.decode("utf-8"))

    def test_claim_limit_is_three(self):
        keys = ["claimwa:ip:9.9.9.9", "claimwa:num:0821111111", "claimwa:sas:15737"]
        limit = self.ns["_CLAIM_WA_LIMIT"]
        window = self.ns["_CLAIM_WA_WINDOW_S"]
        self.assertEqual(limit, 3)
        for _ in range(3):
            self.assertFalse(self.ns["_auth_rate_blocked"](keys, limit, window))
            self.ns["_auth_rate_note_keys"](keys, window)
        self.assertTrue(self.ns["_auth_rate_blocked"](keys, limit, window))


@unittest.skipUnless(FastAPI is not None, "fastapi is required for HTTP tests")
class PrivacyHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = _load_privacy_helpers()
        cls.FastAPI = FastAPI
        cls.TestClient = TestClient

    def setUp(self):
        self.ns["_AUTH_RATE_HITS"].clear()

    def test_login_style_endpoint_returns_429_after_five_failures(self):
        ns = self.ns
        app = self.FastAPI()

        @app.post("/auth/login")
        async def login(request: Request):
            body = await request.json()
            username = str(body.get("username") or "")
            keys = ns["_auth_rate_keys"]("login", ns["_get_client_ip"](request), username)
            if ns["_auth_rate_blocked"](keys, ns["_AUTH_LOGIN_LIMIT"], ns["_AUTH_LOGIN_WINDOW_S"]):
                return ns["_auth_rate_429"]()
            ns["_auth_rate_note_keys"](keys, ns["_AUTH_LOGIN_WINDOW_S"])
            return JSONResponse({"success": False, "error": "Invalid username or password"})

        c = self.TestClient(app)
        for i in range(5):
            r = c.post("/auth/login", json={"username": "4701", "password": "x"})
            self.assertEqual(r.status_code, 200, i)
        r = c.post("/auth/login", json={"username": "4701", "password": "x"})
        self.assertEqual(r.status_code, 429)
        self.assertIn("Too many attempts", r.json().get("error", ""))

    def test_sailor_json_guest_vs_owner(self):
        ns = self.ns
        app = self.FastAPI()
        raw = {
            "sa_id": "15737",
            "name": "Jane",
            "club": "ZVYC",
            "email": "a@b.c",
            "phone_primary": "0820000000",
            "age": 16,
            "date_of_birth": "2010-01-01",
            "year_of_birth": 2010,
        }

        @app.get("/api/sailor/{sailor_id}")
        def sailor(sailor_id: str, request: Request):
            data = dict(raw)
            role = request.headers.get("x-role")
            sas = request.headers.get("x-sas")
            req = SimpleNamespace(role=role, sas=sas)
            ns["_get_session_role"] = lambda r: role
            ns["_get_session_sas_id"] = lambda r: sas
            ns["_session_role_is_club_admin"] = lambda r: False
            if not ns["_viewer_may_see_sailor_pii"](req, sailor_id, data.get("club")):
                data = ns["_redact_sailor_pii"](data)
            return data

        c = self.TestClient(app)
        guest = c.get("/api/sailor/15737")
        self.assertEqual(guest.status_code, 200)
        self.assertIsNone(guest.json()["email"])
        self.assertIsNone(guest.json()["age"])
        self.assertEqual(guest.json()["year_of_birth"], 2010)
        owner = c.get("/api/sailor/15737", headers={"x-role": "sailor", "x-sas": "15737"})
        self.assertEqual(owner.json()["email"], "a@b.c")
        self.assertEqual(owner.json()["age"], 16)
        admin = c.get("/api/sailor/15737", headers={"x-role": "admin", "x-sas": "1"})
        self.assertEqual(admin.json()["email"], "a@b.c")

    def test_standings_omit_age_for_guest(self):
        ns = self.ns
        app = self.FastAPI()

        @app.get("/api/standings/db")
        def standings(request: Request):
            ns["_get_session_role"] = lambda r: request.headers.get("x-role")
            ns["_session_role_is_club_admin"] = lambda r: False
            row = {"name": "Jane", "year_of_birth": 2010, "age": 16}
            if not ns["_session_is_standings_privileged"](request):
                row.pop("age", None)
            return {"rankings": [row]}

        c = self.TestClient(app)
        guest = c.get("/api/standings/db")
        self.assertNotIn("age", guest.json()["rankings"][0])
        self.assertEqual(guest.json()["rankings"][0]["year_of_birth"], 2010)
        admin = c.get("/api/standings/db", headers={"x-role": "super_admin"})
        self.assertEqual(admin.json()["rankings"][0]["age"], 16)


if __name__ == "__main__":
    unittest.main()
