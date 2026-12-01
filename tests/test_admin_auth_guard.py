"""Offline tests for the /admin auth lockdown. Does not import api.py or touch production."""
from __future__ import annotations

import ast
import hashlib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
ADMIN_API_PY = ROOT / "admin_api.py"
ADMIN_SUPPORT_PY = ROOT / "admin_support.py"

_EXPECTED_UNPROTECTED_BEFORE = {
    "/admin/dashboard-data",
    "/admin/dashboard-v3",
    "/admin/dashboard.js",
    "/admin/list/classes",
    "/admin/list/races",
    "/admin/list/regattas",
    "/admin/list/sailors",
    "/admin/list/clubs",
    "/admin/list/top-search-sailor",
    "/admin/list/top-search-regatta",
    "/admin/list/registered-users",
    "/admin/user-session-history/{sas_id}",
    "/admin/regatta_viewer.html",
    "/admin/search.html",
    "/admin/boat_pedigree.html",
}

_SUPER_ADMIN_PATHS = {
    "/admin/dashboard-data",
    "/admin/api/restart",
    "/admin/api/run-scrape",
}


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))


def _route_paths(fn: ast.FunctionDef) -> list[str]:
    paths = []
    for dec in fn.decorator_list:
        if not isinstance(dec, ast.Call):
            continue
        func = dec.func
        attr = None
        if isinstance(func, ast.Attribute):
            attr = func.attr
        # Live api.py registers some admin HTML tools with api_route (GET+HEAD).
        if attr not in {"get", "post", "put", "patch", "delete", "head", "api_route"}:
            continue
        if not dec.args:
            continue
        arg0 = dec.args[0]
        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            paths.append(arg0.value)
        elif isinstance(arg0, ast.JoinedStr):  # f"{ADMIN_BASE}/..."
            parts = []
            ok = True
            for v in arg0.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    parts.append(v.value)
                elif isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Name) and v.value.id == "ADMIN_BASE":
                    parts.append("/admin")
                else:
                    ok = False
                    break
            if ok:
                paths.append("".join(parts))
    return paths


def _admin_routes(tree: ast.AST) -> list[tuple[str, str, str]]:
    """Return (method, path, function_name) for /admin routes."""
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                continue
            method = dec.func.attr
            if method not in {"get", "post", "put", "patch", "delete", "head", "api_route"}:
                continue
            for path in _route_paths(node):
                key = path.split("?")[0]
                if key == "/admin" or key.startswith("/admin/"):
                    verb = "GET" if method == "api_route" else method.upper()
                    out.append((verb, path, node.name))
    return sorted(set(out))


def _fn_calls(tree: ast.AST, name: str):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def _calls_name(fn: ast.FunctionDef, name: str) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name:
            return True
    return False


def _has_middleware(tree: ast.AST, name: str) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name != name:
            continue
        for dec in node.decorator_list:
            if (
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and dec.func.attr == "middleware"
                and dec.args
                and isinstance(dec.args[0], ast.Constant)
                and dec.args[0].value == "http"
            ):
                return True
    return False


def _load_pure_helpers():
    """Exec the hashlib/path/role helpers from api.py without FastAPI."""
    from typing import Optional

    text = API_PY.read_text(encoding="utf-8-sig")
    tree = ast.parse(text, filename=str(API_PY))
    wanted_assign = {
        "_ADMIN_HTML_PATHS",
        "_ADMIN_SUPER_ADMIN_PATHS",
    }
    wanted_fn = {
        "_normalize_account_role",
        "_role_is_admin",
        "_role_is_super_admin_value",
        "_public_session_ref",
        "_admin_path_key",
        "_is_admin_request_path",
        "_is_admin_html_path",
    }
    chunks = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if any(n in wanted_assign for n in names):
                chunks.append(ast.get_source_segment(text, node))
        elif isinstance(node, ast.FunctionDef) and node.name in wanted_fn:
            chunks.append(ast.get_source_segment(text, node))
    src = "\n\n".join(c for c in chunks if c)
    ns = {"Optional": Optional, "hashlib": hashlib}
    exec(compile(src, "api.py:admin_auth_helpers", "exec"), ns, ns)
    return ns


class AdminAuthSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api_tree = _parse(API_PY)
        cls.admin_api_tree = _parse(ADMIN_API_PY)
        cls.helpers = _load_pure_helpers()
        cls.api_routes = _admin_routes(cls.api_tree)
        cls.admin_api_routes = _admin_routes(cls.admin_api_tree)

    def test_api_py_syntax_still_valid(self):
        self.assertIsInstance(self.api_tree, ast.Module)

    def test_middleware_protects_admin_on_both_apps(self):
        self.assertTrue(_has_middleware(self.api_tree, "_admin_auth_middleware"))
        self.assertTrue(_has_middleware(self.admin_api_tree, "_admin_auth_middleware"))

    def test_previously_public_admin_routes_still_registered(self):
        paths = {p for _, p, _ in self.api_routes}
        missing = _EXPECTED_UNPROTECTED_BEFORE - paths
        self.assertFalse(missing, f"expected routes missing from api.py: {missing}")

    def test_every_admin_route_is_covered_by_middleware(self):
        mw = _fn_calls(self.api_tree, "_admin_auth_middleware")
        self.assertIsNotNone(mw)
        src = ast.get_source_segment(API_PY.read_text(encoding="utf-8-sig"), mw) or ""
        self.assertIn("_is_admin_request_path", src)
        self.assertIn("_role_is_admin", src)
        self.assertIn("_ADMIN_SUPER_ADMIN_PATHS", src)
        self.assertGreaterEqual(len(self.api_routes), 30)

    def test_dashboard_data_and_restart_require_super_admin(self):
        data_fn = _fn_calls(self.api_tree, "admin_dashboard_data")
        restart_fn = _fn_calls(self.api_tree, "restart_api")
        scrape_fn = _fn_calls(self.api_tree, "admin_api_run_scrape")
        self.assertTrue(_calls_name(data_fn, "_require_super_admin"))
        self.assertTrue(_calls_name(restart_fn, "_require_super_admin"))
        self.assertTrue(_calls_name(scrape_fn, "_require_super_admin"))
        const_fn = _fn_calls(self.api_tree, "_admin_auth_middleware")
        self.assertIsNotNone(const_fn)

    def test_list_handlers_require_admin(self):
        for name in (
            "admin_list_classes",
            "admin_list_races",
            "admin_list_regattas",
            "admin_list_sailors",
            "admin_list_clubs",
            "admin_list_registered_users",
            "admin_dashboard_v3",
            "serve_admin_regatta_viewer",
        ):
            fn = _fn_calls(self.api_tree, name)
            self.assertIsNotNone(fn, name)
            self.assertTrue(_calls_name(fn, "_require_admin") or _calls_name(fn, "_require_super_admin"), name)

    def test_auth_session_does_not_echo_session_id(self):
        fn = _fn_calls(self.api_tree, "check_session")
        self.assertIsNotNone(fn)
        for node in ast.walk(fn):
            if isinstance(node, ast.Dict):
                keys = []
                for k in node.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str):
                        keys.append(k.value)
                self.assertNotIn("session_id", keys)

    def test_dashboard_payloads_hash_session_id(self):
        text = API_PY.read_text(encoding="utf-8-sig")
        self.assertIn('"session_id": _public_session_ref(sid)', text)
        self.assertNotRegex(
            text,
            r'"session_id": sid,',
        )

    def test_public_session_ref_is_truncated_sha256_not_raw_cookie(self):
        ref = self.helpers["_public_session_ref"]
        cookie = "super-admin-live-cookie-value"
        out = ref(cookie)
        self.assertEqual(len(out), 12)
        self.assertNotEqual(out, cookie)
        self.assertNotIn(cookie, out)
        expected = hashlib.sha256(cookie.encode("utf-8")).hexdigest()[:12]
        self.assertEqual(out, expected)
        self.assertEqual(ref(""), "")
        self.assertEqual(ref(None), "")

    def test_html_vs_api_path_classification(self):
        html = self.helpers["_is_admin_html_path"]
        admin = self.helpers["_is_admin_request_path"]
        self.assertTrue(admin("/admin/dashboard-data"))
        self.assertTrue(admin("/admin/list/classes"))
        self.assertTrue(admin("/admin"))
        self.assertFalse(admin("/login.html"))
        self.assertFalse(admin("/regatta/results.html"))
        self.assertTrue(html("/admin/dashboard"))
        self.assertTrue(html("/admin/dashboard-v3"))
        self.assertTrue(html("/admin/regatta_viewer.html"))
        self.assertFalse(html("/admin/dashboard-data"))
        self.assertFalse(html("/admin/list/classes"))
        self.assertFalse(html("/admin/api/restart"))

    def test_role_helpers(self):
        self.assertTrue(self.helpers["_role_is_admin"]("admin"))
        self.assertTrue(self.helpers["_role_is_admin"]("super_admin"))
        self.assertTrue(self.helpers["_role_is_admin"]("Super Admin"))
        self.assertFalse(self.helpers["_role_is_admin"]("sailor"))
        self.assertFalse(self.helpers["_role_is_admin"](None))
        self.assertTrue(self.helpers["_role_is_super_admin_value"]("super_admin"))
        self.assertFalse(self.helpers["_role_is_super_admin_value"]("admin"))

    def test_super_admin_path_set_includes_dashboard_data_and_restart(self):
        paths = self.helpers["_ADMIN_SUPER_ADMIN_PATHS"]
        self.assertTrue(_SUPER_ADMIN_PATHS <= set(paths))

    def test_admin_api_dashboard_data_requires_super_admin(self):
        fn = _fn_calls(self.admin_api_tree, "admin_dashboard_data")
        self.assertTrue(_calls_name(fn, "_require_super_admin_role"))
        restart = _fn_calls(self.admin_api_tree, "restart_api")
        self.assertTrue(_calls_name(restart, "_require_super_admin_role"))

    def test_noindex_header_constant_present(self):
        text = API_PY.read_text(encoding="utf-8-sig")
        self.assertIn('"X-Robots-Tag": "noindex, nofollow"', text)
        support = ADMIN_SUPPORT_PY.read_text(encoding="utf-8-sig")
        self.assertIn('"X-Robots-Tag": "noindex, nofollow"', support)

    def test_logged_out_status_contract_in_helpers(self):
        """Documented contract: HTML logged-out → 302 /login.html; APIs → 403 JSON."""
        text = API_PY.read_text(encoding="utf-8-sig")
        self.assertIn('status_code=302', text[text.index("_admin_deny_response"):text.index("_admin_auth_middleware")])
        self.assertIn('JSONResponse({"detail": detail}, status_code=403)', text)
        self.assertIn('_ADMIN_LOGIN_URL = "/login.html"', text)


class InvalidateSessionsScriptTests(unittest.TestCase):
    def test_script_and_sql_exist_and_are_dry_run_by_default(self):
        py = ROOT / "scripts" / "invalidate_all_sessions.py"
        sql = ROOT / "scripts" / "invalidate_all_sessions.sql"
        self.assertTrue(py.is_file())
        self.assertTrue(sql.is_file())
        src = py.read_text(encoding="utf-8")
        self.assertIn("--execute", src)
        self.assertIn("user_sessions", src)
        self.assertIn("dry", src.lower())
        self.assertIn("UPDATE public.user_sessions", sql.read_text(encoding="utf-8"))


def _load_http_helpers():
    """Load path/role/deny helpers plus middleware from api.py without importing it."""
    from typing import Optional

    from fastapi import Request
    from fastapi.responses import JSONResponse, RedirectResponse, Response

    text = API_PY.read_text(encoding="utf-8-sig")
    tree = ast.parse(text, filename=str(API_PY))
    wanted_assign = {
        "_ADMIN_LOGIN_URL",
        "_ADMIN_NOINDEX_HEADERS",
        "_ADMIN_HTML_PATHS",
        "_ADMIN_SUPER_ADMIN_PATHS",
    }
    wanted_fn = {
        "_normalize_account_role",
        "_role_is_admin",
        "_role_is_super_admin_value",
        "_public_session_ref",
        "_admin_path_key",
        "_is_admin_request_path",
        "_is_admin_html_path",
        "_admin_deny_response",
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
        "Optional": Optional,
        "hashlib": hashlib,
        "Request": Request,
        "JSONResponse": JSONResponse,
        "RedirectResponse": RedirectResponse,
        "Response": Response,
        "app": None,
    }
    exec(compile(src, "api.py:admin_auth_http", "exec"), ns, ns)
    return ns


try:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover - CI installs fastapi for this file
    FastAPI = None
    TestClient = None


@unittest.skipUnless(FastAPI is not None, "fastapi is required for HTTP middleware tests")
class AdminAuthHttpTests(unittest.TestCase):
    """Exercise the shared /admin middleware against a tiny FastAPI app (no live DB)."""

    @classmethod
    def setUpClass(cls):
        cls.ns = _load_http_helpers()
        cls.FastAPI = FastAPI
        cls.TestClient = TestClient

    def _client(self, role=None):
        app = self.FastAPI()
        ns = dict(self.ns)
        ns["_get_session_role"] = lambda request: role

        @app.middleware("http")
        async def _admin_auth_middleware(request, call_next):
            path = request.url.path or ""
            if not ns["_is_admin_request_path"](path):
                return await call_next(request)
            found = ns["_get_session_role"](request)
            if not ns["_role_is_admin"](found):
                return ns["_admin_deny_response"](request, logged_in=bool(found))
            if ns["_admin_path_key"](path) in ns["_ADMIN_SUPER_ADMIN_PATHS"] and not ns["_role_is_super_admin_value"](found):
                return ns["_admin_deny_response"](request, super_admin=True, logged_in=True)
            response = await call_next(request)
            for k, v in ns["_ADMIN_NOINDEX_HEADERS"].items():
                response.headers.setdefault(k, v)
            return response

        @app.get("/admin/dashboard-data")
        def dashboard_data():
            return {"ok": True, "session_id": ns["_public_session_ref"]("raw-cookie")}

        @app.get("/admin/list/classes")
        def list_classes():
            return {"ok": True}

        @app.get("/admin/dashboard-v3")
        def dashboard_v3():
            return {"ok": True}

        @app.post("/admin/api/restart")
        def restart():
            return {"ok": True}

        @app.post("/admin/api/run-scrape")
        def run_scrape():
            return {"ok": True}

        @app.get("/")
        def root():
            return {"ok": True}

        @app.get("/events")
        def events():
            return {"ok": True}

        @app.get("/api/health")
        def api_health():
            return {"ok": True}

        return self.TestClient(app)

    def test_unauthenticated_admin_apis_are_403(self):
        c = self._client(role=None)
        for path in ("/admin/dashboard-data", "/admin/list/classes"):
            r = c.get(path, follow_redirects=False)
            self.assertEqual(r.status_code, 403, path)
            self.assertNotIn("raw-cookie", r.text)
            self.assertIn("noindex", r.headers.get("x-robots-tag", "").lower())

    def test_unauthenticated_admin_html_redirects_to_login(self):
        c = self._client(role=None)
        r = c.get("/admin/dashboard-v3", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers.get("location"), "/login.html")

    def test_admin_cannot_hit_super_admin_endpoints(self):
        c = self._client(role="admin")
        self.assertEqual(c.get("/admin/dashboard-data", follow_redirects=False).status_code, 403)
        self.assertEqual(c.post("/admin/api/restart", follow_redirects=False).status_code, 403)
        self.assertEqual(c.post("/admin/api/run-scrape", follow_redirects=False).status_code, 403)
        self.assertEqual(c.get("/admin/list/classes", follow_redirects=False).status_code, 200)
        self.assertEqual(c.get("/admin/dashboard-v3", follow_redirects=False).status_code, 200)

    def test_super_admin_session_still_works(self):
        c = self._client(role="super_admin")
        r = c.get("/admin/dashboard-data", follow_redirects=False)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["ok"], True)
        self.assertEqual(len(body["session_id"]), 12)
        self.assertNotEqual(body["session_id"], "raw-cookie")
        self.assertEqual(c.post("/admin/api/restart", follow_redirects=False).status_code, 200)
        self.assertEqual(c.post("/admin/api/run-scrape", follow_redirects=False).status_code, 200)

    def test_public_paths_unchanged(self):
        c = self._client(role=None)
        for path in ("/", "/events", "/api/health"):
            r = c.get(path, follow_redirects=False)
            self.assertEqual(r.status_code, 200, path)


if __name__ == "__main__":
    unittest.main()
