"""Signup / claim ease: sailor-choice after verify, DOB, banner link, Google fallback, 24h TTL."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
SIGNUP = ROOT / "signup.html"
VERIFY = ROOT / "verify-link.html"
LOGIN = ROOT / "login.html"
INDEX = ROOT / "index.html"
BLANK = ROOT / "blank.html"
CLAIM_JS = ROOT / "js" / "regatta-claim-cta.js"


def _api() -> str:
    return API_PY.read_text(encoding="utf-8")


class DualCopiesTests(unittest.TestCase):
    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), (ROOT / "api" / "api.py").read_bytes())

    def test_signup_copies_identical(self):
        self.assertEqual(SIGNUP.read_bytes(), (ROOT / "sailingsa" / "frontend" / "signup.html").read_bytes())

    def test_verify_copies_identical(self):
        self.assertEqual(VERIFY.read_bytes(), (ROOT / "sailingsa" / "frontend" / "verify-link.html").read_bytes())

    def test_login_frontend_copy_identical(self):
        self.assertEqual(LOGIN.read_bytes(), (ROOT / "sailingsa" / "frontend" / "login.html").read_bytes())

    def test_claim_js_copies_identical(self):
        self.assertEqual(CLAIM_JS.read_bytes(), (ROOT / "sailingsa" / "frontend" / "js" / "regatta-claim-cta.js").read_bytes())


class VerifySailorChoiceTests(unittest.TestCase):
    def test_verify_html_routes_sailor_choice(self):
        html = VERIFY.read_text(encoding="utf-8")
        self.assertIn("sailor_choice_required", html)
        self.assertIn("/signup.html?step=sailor-choice", html)
        self.assertIn("Resend link", html)

    def test_api_inline_verify_js_routes_sailor_choice(self):
        src = _api()
        self.assertIn('if (data.sailor_choice_required)', src)
        self.assertIn("/signup.html?step=sailor-choice", src)
        self.assertIn("@app.post(\"/auth/verify-link/resend\")", src)
        self.assertIn("_verify_link_expired_html", src)

    def test_signup_opens_sailor_choice_step(self):
        html = SIGNUP.read_text(encoding="utf-8")
        self.assertIn("sailor-choice", html)
        self.assertIn("bootParams.get('step')", html)
        self.assertIn("Which sailor are you?", html)
        self.assertIn("None of these", html)
        self.assertIn("Skip for now", html)
        self.assertIn("YOB ", html)


class DobAndPasswordTests(unittest.TestCase):
    def test_pending_signup_stores_date_of_birth(self):
        src = _api()
        chunk = src.split('if channel == "email":', 1)[1].split("cid, pin = _auth_id.issue_pin_challenge", 1)[0]
        self.assertIn('"date_of_birth": _iso_date_only(body.get("date_of_birth"))', chunk)
        self.assertIn("_apply_signup_profile_fields", src.split("def _complete_register_from_email_link", 1)[1].split("def _fulfill_verified_challenge", 1)[0])

    def test_password_min_matches_live_seven(self):
        src = _api()
        self.assertIn("_SIGNUP_PASSWORD_MIN = 7", src)
        html = SIGNUP.read_text(encoding="utf-8")
        self.assertIn("At least 7 characters", html)
        self.assertIn("password.length >= 7", html)
        self.assertNotIn("password.length >= 6", html)
        self.assertNotIn("at least 6 characters", html.lower())

    def test_public_redacts_dob_keeps_yob(self):
        src = _api()
        keys = src.split("_SAILOR_PII_KEYS = (", 1)[1].split(")", 1)[0]
        self.assertIn('"date_of_birth"', keys)
        self.assertIn("_redact_sailor_pii", src)


class ClaimPromptTests(unittest.TestCase):
    def test_regatta_claim_cta_additive(self):
        src = _api()
        self.assertIn("ssa-regatta-claim-cta", src)
        self.assertIn("/js/regatta-claim-cta.js?v=20261214d", src)
        self.assertIn("fleet_joined + _roundup_a + claim_cta", src)
        self.assertNotIn("mm_card + _roundup_a + banner_top", src)
        js = CLAIM_JS.read_text(encoding="utf-8")
        self.assertNotIn("Is this you? Claim", js)
        self.assertNotIn("insertAdjacentElement", js)
        self.assertIn("Is This You?", js)
        self.assertIn("Claim Your Profile", js)
        self.assertIn("SHOW_MS = 2800", js)
        self.assertIn("sameIdentity", js)
        self.assertIn("pendingLink", js)
        self.assertIn("ssa-claim-hover", js)
        self.assertIn("a.ssa-row-claim{display:none!important;}", js)

    def test_claim_status_accepts_sas_ids_batch(self):
        src = _api()
        fn = src.split("def api_sailor_claim_status", 1)[1].split("@app.get(\"/api/sailor/{sailor_id}\")", 1)[0]
        self.assertIn("sas_ids", fn)
        self.assertIn("out_list", fn)

    def test_home_banner_is_real_link(self):
        for path in (INDEX, BLANK, ROOT / "sailingsa" / "frontend" / "index.html"):
            html = path.read_text(encoding="utf-8")
            self.assertIn('id="temp-landing-claim-profile-banner"', html)
            self.assertIn('href="/signup.html?signup=1"', html)
            self.assertIn("ssa-home-signup-link", html)


class GoogleAndPrivacyTests(unittest.TestCase):
    def test_no_forced_gmail_redirect(self):
        html = SIGNUP.read_text(encoding="utf-8")
        self.assertNotIn("if (isGmail)", html)
        self.assertNotIn("forceGoogle", html)
        self.assertIn("never force a redirect", html.lower())
        self.assertIn("email_fallback", html)
        self.assertIn("ssaOpenAuthUrl", html)
        self.assertIn("window.top", html)

    def test_google_errors_include_email_fallback(self):
        src = _api()
        self.assertIn('"email_fallback": "1"', src)
        cb = src.split("async def google_callback", 1)[1].split("async def", 1)[0]
        self.assertIn('q["email_fallback"] = "1"', cb)
        self.assertIn("sas_id", src.split("async def google_auth", 1)[1].split("async def google_callback", 1)[0])

    def test_privacy_linked_from_auth_forms(self):
        signup = SIGNUP.read_text(encoding="utf-8")
        login = LOGIN.read_text(encoding="utf-8")
        self.assertGreaterEqual(signup.count('href="/privacy"'), 3)
        self.assertIn('href="/privacy"', login)
        self.assertIn("ssa-auth-privacy", signup)

    def test_verify_ttl_is_24h(self):
        src = _api()
        self.assertIn("_SIGNUP_LINK_TTL_SECONDS = 24 * 3600", src)
        self.assertIn("This link expires in 24 hours.", src)
        self.assertIn('DEPLOY_MARKER = "2026-12-14-SIGNUP-CLAIM"', src)

    def test_one_tap_claim_skips_confirm(self):
        html = SIGNUP.read_text(encoding="utf-8")
        self.assertIn("showRegistrationDataForm();", html)
        self.assertIn("__keepRegFormValues", html)


class ClaimStatusOrderTests(unittest.TestCase):
    def test_claim_status_still_above_sailor_catchall(self):
        tree = ast.parse(_api())
        claim_line = sailor_line = None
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


if __name__ == "__main__":
    unittest.main()
