"""Public GET /dev-1?embed=1&sas_id=<digits> for logged-out sailor search cards."""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path
from urllib.parse import quote

try:
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
    from fastapi.testclient import TestClient
    from starlette.requests import Request
except ImportError:  # pragma: no cover
    FastAPI = None
    HTMLResponse = None
    PlainTextResponse = None
    RedirectResponse = None
    TestClient = None
    Request = None

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
INDEX_HTML = ROOT / "index.html"
FRONTEND_INDEX_HTML = ROOT / "sailingsa" / "frontend" / "index.html"
INDEX_JS = ROOT / "js" / "extracted" / "index-script-b6cfa28521.js"
FRONTEND_INDEX_JS = ROOT / "sailingsa" / "frontend" / "js" / "extracted" / "index-script-b6cfa28521.js"
BLANK_HTML = ROOT / "blank.html"
FRONTEND_BLANK_HTML = ROOT / "sailingsa" / "frontend" / "blank.html"

_JS_GUARD = "if (!r.ok || r.redirected || /login\\.html/.test(r.url || '')) throw new Error('dev1 ' + r.status);"
_CACHE_BUSTER = "index-script-b6cfa28521.js?v=orphankill20261216"


def _load_helpers():
    text = API_PY.read_text(encoding="utf-8-sig")
    tree = ast.parse(text, filename="api.py")
    wanted_assign = {
        "_ADMIN_TOOL_EXACT",
        "_ADMIN_TOOL_PREFIXES",
        "_DEV1_PUBLIC_EMBED_PATHS",
        "_DEV1_EMBED_TRUTHY",
    }
    wanted_fn = {
        "_admin_tool_path",
        "_is_dev1_embed_http",
        "_dev1_embed_sas_id_ok",
        "_admin_tool_gate",
        "_strip_guest_dev1_embed_pii",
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
        "re": re,
        "quote": quote,
        "Request": Request,
        "HTMLResponse": HTMLResponse,
        "PlainTextResponse": PlainTextResponse,
        "RedirectResponse": RedirectResponse,
        "app": None,
        "_get_session_role": lambda request: None,
        "_get_session_sas_id": lambda request: None,
    }
    exec(compile(src, "api.py:dev1_embed_gate", "exec"), ns, ns)
    return ns, src


class Dev1EmbedSourceTests(unittest.TestCase):
    def test_js_guard_in_index_script_and_blank(self):
        for path in (INDEX_JS, FRONTEND_INDEX_JS, BLANK_HTML, FRONTEND_BLANK_HTML):
            text = path.read_text(encoding="utf-8")
            self.assertGreaterEqual(text.count(_JS_GUARD), 2, path)
            self.assertIn("showLoginRequiredPopup", text)
            self.assertIn("/signup.html?signup=1", text)
            self.assertIn("&sas_id=", text)

    def test_cache_buster_bumped(self):
        for path in (INDEX_HTML, FRONTEND_INDEX_HTML):
            text = path.read_text(encoding="utf-8")
            self.assertIn(_CACHE_BUSTER, text)
            self.assertNotIn("index-script-b6cfa28521.js?v=cardfit20261130", text)

    def test_guest_ssa_ranks_stay_hidden_without_session(self):
        src = API_PY.read_text(encoding="utf-8")
        self.assertIn("_show_ssa_public_ui = _preview_ssa_v2 or bool(str(session_sas_id or \"\").strip())", src)
        self.assertIn("if not _show_ssa_public_ui:", src)
        self.assertIn("_dev1_ssa_brand_box_html = \"\"", src)
        self.assertIn("_strip_guest_dev1_embed_pii", src)

    def test_full_dev1_and_sibling_tools_stay_gated(self):
        src = API_PY.read_text(encoding="utf-8")
        for needle in ('"/dev-1"', '"/dev-1/"', '"/dev1"', '"/dev1/"', '"/temp-landing"', '"/search.html"'):
            self.assertIn(needle, src)
        self.assertIn("_DEV1_PUBLIC_EMBED_PATHS", src)
        self.assertNotIn("/dev1", "".join(re.findall(r"_DEV1_PUBLIC_EMBED_PATHS = \([^)]+\)", src)))


class StripGuestPiiTests(unittest.TestCase):
    def setUp(self):
        self.ns, _ = _load_helpers()
        self.strip = self.ns["_strip_guest_dev1_embed_pii"]

    def test_strips_email_phone_dob(self):
        html = (
            '<a href="mailto:secret@example.com">mail</a>'
            '<a href="tel:+27123456789">call</a>'
            '<div data-email="secret@example.com" data-phone="012" data-dob="1990-01-01">'
            "date_of_birth:1990-01-01 year_of_birth=1990 leak@foo.com</div>"
        )
        out = self.strip(html)
        self.assertNotIn("secret@example.com", out)
        self.assertNotIn("leak@foo.com", out)
        self.assertNotIn("mailto:", out.lower())
        self.assertNotIn("tel:+27", out.lower())
        self.assertNotIn("data-email=", out.lower())
        self.assertNotIn("data-phone=", out.lower())
        self.assertNotIn("data-dob=", out.lower())
        self.assertNotIn("1990-01-01", out)
        self.assertNotIn("year_of_birth=1990", out)

    def test_keeps_card_markup(self):
        html = '<div class="sa-approved-sailor-card">Jane Helm</div>'
        self.assertEqual(self.strip(html), html)


@unittest.skipUnless(FastAPI is not None, "fastapi is required for HTTP middleware tests")
class Dev1EmbedHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base_ns, cls.gate_src = _load_helpers()
        cls.FastAPI = FastAPI
        cls.TestClient = TestClient

    def _client(self, role=None, sas_id=None):
        ns = dict(self.base_ns)
        ns["_get_session_role"] = lambda request: role
        ns["_get_session_sas_id"] = lambda request: sas_id
        exec(compile(self.gate_src, "api.py:dev1_embed_gate_client", "exec"), ns, ns)
        app = self.FastAPI()
        app.middleware("http")(ns["_admin_tool_gate"])

        @app.api_route("/dev-1", methods=["GET", "HEAD"])
        @app.api_route("/dev-1/", methods=["GET", "HEAD"])
        def dev1():
            return HTMLResponse("<html><body>dev1 card</body></html>")

        @app.get("/dev1/")
        def fat_dev1():
            return HTMLResponse("fat-dev1")

        @app.get("/temp-landing")
        def temp_landing():
            return HTMLResponse("temp-landing")

        @app.get("/search.html")
        def search_html():
            return HTMLResponse("search")

        return self.TestClient(app)

    def test_logged_out_embed_returns_200_html_noindex(self):
        c = self._client(role=None, sas_id=None)
        r = c.get("/dev-1?embed=1&sas_id=15737", follow_redirects=False)
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/html", r.headers.get("content-type", ""))
        self.assertIn("dev1 card", r.text)
        self.assertIn("noindex", r.headers.get("x-robots-tag", "").lower())
        self.assertIn("nofollow", r.headers.get("x-robots-tag", "").lower())

    def test_logged_out_embed_head_ok(self):
        c = self._client()
        r = c.head("/dev-1?embed=true&sas_id=15737", follow_redirects=False)
        self.assertEqual(r.status_code, 200)
        self.assertIn("noindex", r.headers.get("x-robots-tag", "").lower())

    def test_logged_out_full_dev1_redirects(self):
        c = self._client()
        r = c.get("/dev-1", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login.html", r.headers.get("location", ""))
        self.assertIn("noindex", r.headers.get("x-robots-tag", "").lower())

    def test_embed_without_sas_id_redirects(self):
        c = self._client()
        r = c.get("/dev-1?embed=1", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login.html", r.headers.get("location", ""))

    def test_non_digit_sas_id_is_400(self):
        c = self._client()
        r = c.get("/dev-1?embed=1&sas_id=abc", follow_redirects=False)
        self.assertEqual(r.status_code, 400)
        self.assertIn("noindex", r.headers.get("x-robots-tag", "").lower())

    def test_signed_in_non_admin_embed_is_200(self):
        c = self._client(role="sailor", sas_id="9911")
        r = c.get("/dev-1?embed=1&sas_id=15737", follow_redirects=False)
        self.assertEqual(r.status_code, 200)
        self.assertIn("dev1 card", r.text)
        self.assertIn("noindex", r.headers.get("x-robots-tag", "").lower())

    def test_signed_in_non_admin_full_dev1_is_403(self):
        c = self._client(role="sailor", sas_id="9911")
        r = c.get("/dev-1", follow_redirects=False)
        self.assertEqual(r.status_code, 403)

    def test_sibling_admin_tools_stay_closed(self):
        c = self._client()
        for path in ("/dev1/", "/temp-landing", "/search.html"):
            r = c.get(path, follow_redirects=False)
            self.assertEqual(r.status_code, 302, path)
            self.assertIn("/login.html", r.headers.get("location", ""))


if __name__ == "__main__":
    unittest.main()
