"""Email signup confirm, returnTo sanitising, and claim-status route."""
from __future__ import annotations

import ast
import hashlib
import json
import logging
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

try:
    from fastapi import FastAPI, Query
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    FastAPI = None
    Query = None
    TestClient = None

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
VERIFY_HTML = ROOT / "verify-link.html"


def _api_src() -> str:
    return API_PY.read_text(encoding="utf-8")


def _exec_helpers():
    src = _api_src()
    start = src.index("def _safe_relative_return_to")
    end = src.index("def _oauth_landing_page")
    ns = {"Any": object, "BaseException": BaseException}
    exec(compile(src[start:end], "api.py:auth_helpers", "exec"), ns, ns)
    return ns


class FakeCursor:
    def __init__(self, existing=None, fail_insert=False):
        self.existing = existing
        self.fail_insert = fail_insert
        self.sqls = []
        self._last = ""
        self.password_hashes = []

    def execute(self, sql, params=None):
        self.sqls.append(sql)
        self._last = sql
        if self.fail_insert and "INSERT INTO public.user_accounts" in sql and "RETURNING" in sql:
            raise RuntimeError("insert failed")
        if "password_hash" in sql and params:
            self.password_hashes.append(params)

    def fetchone(self):
        if "SELECT account_id, sas_id" in self._last:
            return self.existing
        if "RETURNING account_id" in self._last:
            return {"account_id": 77}
        return None

    def close(self):
        pass


class FakeConn:
    def __init__(self, cur):
        self._cur = cur
        self.commits = 0
        self.rollbacks = 0

    def cursor(self, **kw):
        return self._cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def _register_ns(cur):
    src = _api_src()
    start = src.index("def _complete_register_from_email_link")
    end = src.index("def _fulfill_verified_challenge")
    conn = FakeConn(cur)

    class Auth:
        def account_writes_sas(self, ownership):
            return ownership == "self"

    ns = {
        "json": json,
        "re": __import__("re"),
        "get_db_connection": lambda: conn,
        "return_db_connection": lambda c: None,
        "psycopg2": SimpleNamespace(extras=SimpleNamespace(RealDictCursor=object)),
        "_resolve_signup_identity": lambda relationship, sas_id: ("pending_match", ""),
        "_auth_id": Auth(),
        "_require_sailor_contact": lambda *a, **k: None,
        "_sas_profile_claimed": lambda *a, **k: False,
        "_ensure_public_member_sas": lambda *a, **k: "PUB_1",
        "_apply_signup_profile_fields": lambda *a, **k: None,
        "_iso_date_only": lambda v: str(v)[:10] if v else "",
        "_create_login_session_record": lambda *a, **k: "sess-token-1",
        "_CLAIMED_PROFILE_ERROR": "claimed",
        "_remember_admin_password": lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not write admin password")),
        "_send_registered_followup_email": lambda *a, **k: None,
        "logging": logging,
    }
    exec(compile(src[start:end], "api.py:complete_register", "exec"), ns, ns)
    ns["_conn"] = conn
    return ns


def _hint(email="pat@example.com", password="Secret9a"):
    pending = {
        "email": email,
        "phone": "",
        "sas_id": "",
        "relationship": "pending",
        "password_hash": hashlib.sha256(password.encode()).hexdigest(),
        "full_name": "Pat Sailor",
    }
    return "register-link:" + json.dumps(pending, separators=(",", ":"))


class SafeReturnToTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = _exec_helpers()

    def test_accepts_same_origin_relative(self):
        fn = self.ns["_safe_relative_return_to"]
        self.assertEqual(fn("/sailor/jane", "/"), "/sailor/jane")
        self.assertEqual(fn("/signup.html?sas_id=1", "/"), "/signup.html?sas_id=1")

    def test_rejects_open_redirects(self):
        fn = self.ns["_safe_relative_return_to"]
        self.assertEqual(fn("//evil.example", "/"), "/")
        self.assertEqual(fn("https://evil.example/", "/"), "/")
        self.assertEqual(fn("javascript:alert(1)", "/home"), "/home")
        self.assertEqual(fn("/\\evil", "/"), "/")
        self.assertEqual(fn("/http://evil", "/"), "/")

    def test_link_errors_are_generic(self):
        body, status = self.ns["_auth_link_client_error"](NameError("name 'password' is not defined"))
        self.assertEqual(status, 400)
        self.assertNotIn("password", body["error"])
        self.assertNotIn("name '", body["error"])
        expired, estatus = self.ns["_auth_link_client_error"](ValueError("token expired"))
        self.assertEqual(estatus, 400)
        self.assertTrue(expired.get("expired"))
        self.assertEqual(expired.get("resend_url"), "/auth/verify-link?expired=1")
        used, ustatus = self.ns["_auth_link_client_error"](ValueError("already used"))
        self.assertEqual(ustatus, 409)
        self.assertIn("already confirmed", used["error"].lower())
        self.assertEqual(used.get("login_url"), "/login.html")


class EmailSignupCompleteTests(unittest.TestCase):
    def test_creates_account_from_stored_hash_and_sets_session(self):
        cur = FakeCursor()
        ns = _register_ns(cur)
        ch = SimpleNamespace(account_hint=_hint(), destination="pat@example.com")
        payload, token = ns["_complete_register_from_email_link"](SimpleNamespace(), ch)
        self.assertTrue(payload["success"] and payload["ok"])
        self.assertEqual(token, "sess-token-1")
        self.assertEqual(payload["session_token"], "sess-token-1")
        self.assertEqual(ns["_conn"].commits, 1)
        self.assertTrue(any("password_hash" in sql for sql in cur.sqls))
        self.assertTrue(cur.password_hashes)
        stored = hashlib.sha256(b"Secret9a").hexdigest()
        self.assertTrue(any(stored in params for params in cur.password_hashes))

    def test_existing_account_logs_in_instead_of_error(self):
        cur = FakeCursor(existing={"account_id": 5, "sas_id": "PUB_9"})
        ns = _register_ns(cur)
        ch = SimpleNamespace(account_hint=_hint(), destination="pat@example.com")
        payload, token = ns["_complete_register_from_email_link"](SimpleNamespace(), ch)
        self.assertTrue(payload["already_registered"])
        self.assertTrue(payload["success"])
        self.assertEqual(token, "sess-token-1")
        self.assertEqual(payload["account_id"], 5)

    def test_failed_insert_rolls_back_and_has_no_session(self):
        cur = FakeCursor(fail_insert=True)
        ns = _register_ns(cur)
        ch = SimpleNamespace(account_hint=_hint(), destination="pat@example.com")
        with self.assertRaises(RuntimeError):
            ns["_complete_register_from_email_link"](SimpleNamespace(), ch)
        self.assertEqual(ns["_conn"].commits, 0)
        self.assertGreaterEqual(ns["_conn"].rollbacks, 1)

    def test_source_does_not_write_admin_visible_password(self):
        src = _api_src()
        chunk = src.split("def _complete_register_from_email_link", 1)[1].split(
            "def _fulfill_verified_challenge", 1
        )[0]
        self.assertNotIn("_remember_admin_password", chunk)
        self.assertNotIn("admin_visible_password", chunk)
        self.assertIn("password_hash", chunk)


class ConfirmConsumeOrderTests(unittest.TestCase):
    def test_token_consumed_only_after_register_succeeds(self):
        src = _api_src()
        chunk = src.split("def _confirm_register_link_after_peek", 1)[1].split(
            "@app.get(\"/auth/verify-link\")", 1
        )[0]
        complete_at = chunk.find("_complete_register_from_email_link")
        consume_at = chunk.find("confirm_link_challenge")
        self.assertGreater(complete_at, 0)
        self.assertGreater(consume_at, complete_at)

    def test_confirm_json_does_not_echo_exceptions(self):
        src = _api_src()
        chunk = src.split("async def auth_verify_link_confirm", 1)[1].split(
            "@app.post(\"/auth/challenge/send\")", 1
        )[0]
        self.assertNotIn('{"error": str(e)}', chunk)
        self.assertNotIn("JSONResponse({\"error\": str(e)}", chunk)
        self.assertIn("_auth_link_client_error", chunk)
        self.assertIn("preview_link_challenge", chunk)

    def test_failed_register_does_not_call_confirm(self):
        consumed = []

        class Auth:
            def confirm_link_challenge(self, store, token):
                consumed.append(token)

        src = _api_src()
        start = src.index("def _confirm_register_link_after_peek")
        end = src.index("@app.get(\"/auth/verify-link\")")
        ns = {
            "_complete_register_from_email_link": lambda *a, **k: (_ for _ in ()).throw(RuntimeError("create failed")),
            "_auth_id": Auth(),
            "_safe_relative_return_to": lambda value, default="/": default,
            "logging": SimpleNamespace(exception=lambda *a, **k: None),
        }
        exec(compile(src[start:end], "api.py:confirm_peek", "exec"), ns, ns)
        with self.assertRaises(RuntimeError):
            ns["_confirm_register_link_after_peek"](
                SimpleNamespace(), object(), "tok", SimpleNamespace(), "/"
            )
        self.assertEqual(consumed, [])

    def test_retry_same_link_after_success_does_not_error(self):
        cur = FakeCursor(existing={"account_id": 5, "sas_id": "PUB_9"})
        ns = _register_ns(cur)
        ch = SimpleNamespace(account_hint=_hint(), destination="pat@example.com")
        payload, token = ns["_complete_register_from_email_link"](SimpleNamespace(), ch)
        self.assertTrue(payload["success"])
        self.assertTrue(payload.get("already_registered"))
        self.assertEqual(token, "sess-token-1")


class ClaimStatusRouteTests(unittest.TestCase):
    def test_registered_above_sailor_id_catchall(self):
        src = _api_src()
        tree = ast.parse(src)
        claim_line = None
        sailor_line = None
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            paths = []
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and dec.args:
                    arg0 = dec.args[0]
                    if isinstance(arg0, ast.Constant):
                        paths.append(arg0.value)
            if "/api/sailor/claim-status" in paths:
                claim_line = node.lineno
            if "/api/sailor/{sailor_id}" in paths:
                sailor_line = node.lineno
        self.assertIsNotNone(claim_line)
        self.assertIsNotNone(sailor_line)
        self.assertLess(claim_line, sailor_line)

    @unittest.skipUnless(FastAPI is not None, "fastapi is required for HTTP route-order test")
    def test_response_shape_and_fastapi_order(self):
        app = FastAPI()

        @app.get("/api/sailor/claim-status")
        def claim_status(sas_id: str = Query(None)):
            claimed = sas_id == "27160"
            out = {"claimed": claimed}
            if sas_id == "27160":
                out["is_mine"] = False
            return out

        @app.get("/api/sailor/{sailor_id}")
        def sailor_details(sailor_id: str):
            return {"swallowed": True, "sailor_id": sailor_id}

        c = TestClient(app)
        r = c.get("/api/sailor/claim-status", params={"sas_id": "27160"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["claimed"], True)
        self.assertNotIn("email", r.json())
        self.assertNotIn("name", r.json())
        r2 = c.get("/api/sailor/claim-status", params={"sas_id": "9914"})
        self.assertEqual(r2.json(), {"claimed": False})
        swallowed = c.get("/api/sailor/claim-status")
        self.assertNotEqual(swallowed.json().get("swallowed"), True)


class VerifyLinkPageTests(unittest.TestCase):
    def test_js_treats_success_or_ok(self):
        html = VERIFY_HTML.read_text(encoding="utf-8")
        self.assertIn("data.success || data.ok", html)
        self.assertIn("ssaSafeReturnTo", html)
        self.assertIn('charAt(1) === "/"', html)
        self.assertNotIn("status.textContent = data.error", html)

    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), (ROOT / "api" / "api.py").read_bytes())


if __name__ == "__main__":
    unittest.main()
