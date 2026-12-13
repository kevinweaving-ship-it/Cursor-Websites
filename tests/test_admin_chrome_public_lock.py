"""Public / Super Admin (edit) / News type must never leak to non-admins."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = (ROOT / "api.py").read_text()
JS = (ROOT / "sailingsa/frontend/js/regatta-sa-toolbar.js").read_text()
JS_PUB = (ROOT / "js/regatta-sa-toolbar.js").read_text()


def test_session_helper_exists_and_is_used_for_toolbar():
    assert "def _session_may_see_admin_chrome(request" in API
    assert API.count("is_sa = _session_may_see_admin_chrome(request)") >= 4
    assert "is_sa = True" not in API
    assert "ADMIN_CHROME_PUBLIC_LOCK.md" in API


def test_toolbar_html_gated_and_hidden_until_ok():
    assert "#regattaSaModeWrap{display:none!important}" in API
    assert "#regattaSaModeWrap.regatta-sa-mode-wrap--ok{display:flex!important" in API
    assert (
        "#regattaSaModeWrap.regatta-sa-mode-wrap--ok:not(:has(#regattaSaEditToggle:checked))>:not(.regatta-sa-switch){display:none!important}"
        in API
    )
    assert 'regatta-sa-toolbar.js?v=saLock1' in API


def test_js_defaults_public_and_strips_without_admin_session():
    assert JS == JS_PUB
    assert "sessionMaySeeAdminChrome" in JS
    assert "/auth/session" in JS
    assert "stripWrap(wrap)" in JS
    assert "i.checked = v === '1'" in JS
    assert "i.checked = false" in JS
    assert "else i.checked = true" not in JS
    assert "i.checked = true" not in JS
    assert "is_super_admin === true" in JS
    assert "super_admin" in JS
    assert "ADMIN_CHROME_PUBLIC_LOCK.md" in JS


def test_event_and_host_header_logos_share_gold_mp_box():
    assert "ssa-header-logo-gold" in API
    assert ".regatta-page .header:not(.header--lipton)" in API
    assert ".regatta-page .class-header--with-logos" in API
    assert "img.regatta-header-club-logo-img" in API
    assert "img.class-header-logo-img" in API
    assert "grid-template-columns:72px minmax(0,1fr) 72px!important" in API
    assert "max-height:52px!important;max-width:72px!important" in API
    assert "height:52px!important;max-height:52px!important;overflow:hidden!important" in API
    assert ".header:not(.header--lipton) .regatta-header-club-logo-img{max-height:min(34vw,180px)" not in API
    assert "min(34vw, 180px)" not in API
    assert "min(62vw, 440px)" not in API
    css = (ROOT / "css/main.css").read_text()
    fe = (ROOT / "sailingsa/frontend/css/main.css").read_text()
    for sheet in (css, fe):
        assert "min(34vw, 180px)" not in sheet
        assert "min(62vw, 440px)" not in sheet
        assert "grid-template-columns: 72px minmax(0, 1fr) 72px !important" in sheet
        assert "img.regatta-header-club-logo-img" in sheet
        assert ".class-header--with-logos .class-header-club-logo-col img" in sheet
    readme = (ROOT / "docs/EVENT_HEADER_LOGO_SIZE.md").read_text()
    assert "72" in readme and "52" in readme
    assert "844" in readme
    assert "getBoundingClientRect" in readme
    assert "/class-" in readme
    agents = (ROOT / "AGENTS.md").read_text()
    assert "EVENT_HEADER_LOGO_SIZE.md" in agents
    assert "72×52" in agents or "72x52" in agents or "72px" in agents


def test_lock_readme_exists():
    lock = (ROOT / "docs/ADMIN_CHROME_PUBLIC_LOCK.md").read_text()
    assert "never show on public pages" in lock.lower() or "Never" in lock
    assert "_session_may_see_admin_chrome" in lock
    assert "any URL" in lock or "every URL" in lock.lower()
    agents = (ROOT / "AGENTS.md").read_text()
    assert "ADMIN_CHROME_PUBLIC_LOCK.md" in agents
    assert (ROOT / "docs/EVENT_URL_PUBLIC_RULES.md").is_file()
    assert (ROOT / "docs/ROUNDUP_PUBLIC_COPY_RULES.md").is_file()
