from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RID = "2026-12-13-ldyc-mirror-nationals"


def _js(name: str) -> str:
    return (ROOT / "js" / name).read_text()


def test_midmar_live_media_keeps_mirror_mount():
    src = _js("midmar-live-media.js")
    assert "function isMirrorNats()" in src
    assert RID in src
    assert "isTscCape() || isMirrorNats()" in src
    assert "isHycVenue() || isTscCape() || isMirrorNats()" in src
    assert "var sa = isHycVenue() || isMirrorNats() ? null : makeSaCard();" in src
    assert "/artwork/Class%20Logo/Mirror-Class-Logo.png" in src
    assert "mm-lipton-reels-card.js?v=mirrormm5" in src
    assert "mm-lipton-reels-card.js?v=mirrormm1" not in src
    pin = src.index("if (isMirrorNats())")
    sort = src.index("list = (videos || []).slice().sort")
    assert pin < sort


def test_reels_sort_newest_left_not_hyc_pin():
    src = _js("mm-lipton-reels-card.js")
    assert "function isMirrorNats()" in src
    assert RID in src
    mirror_sort = src.index("if (isMirrorNats()) {\n      list.sort(byRecent);")
    hyc_sort = src.index("if (isHycClubRacing()) {")
    assert mirror_sort < hyc_sort
    assert "isHycClubRacing() || isMirrorNats()" not in src.split("function sortVideos")[1].split("function aspectCss")[0]
    assert "function pinRailStart(root)" in src
    assert "rail.scrollTo({ left: 0, behavior: 'auto' })" in src
    assert "var mirrorNats = rid === '2026-12-13-ldyc-mirror-nationals';" in src
    assert "sonnetNats || tscCape || mirrorNats" in src
    poll = src.split("function startFeedPoll")[1].split("function layoutCompactStrip")[0]
    assert "/mm-clips" in poll
    assert "pinRailStart(root)" in poll
    assert "window.location.reload()" not in poll


def test_readme_locks_newest_left_and_whatsapp():
    doc = (ROOT / "docs" / "MIRROR_NATS_LIVE_MEDIA.md").read_text()
    assert RID in doc
    assert "Newest clip is always LEFT" in doc
    assert "isMirrorNats()" in doc
    assert "look_mirror_class_whatsapp.py" in doc
    assert "whatsapp-results-urls.json" in doc
    assert "Never strip" in doc or "Never strip `isMirrorNats()`" in doc


def test_clip_order_mirror_ignores_pin():
    from sailingsa.backend.mm_clip_order import sort_public_videos

    videos = [
        {"id": "zip", "pinned": True, "started_at": "2026-12-13T13:00:00+02:00"},
        {"id": "old", "started_at": "2026-12-14T15:20:00+02:00"},
        {"id": "new", "started_at": "2026-12-14T16:15:00+02:00"},
    ]
    out = sort_public_videos(videos, RID)
    assert [v["id"] for v in out] == ["new", "old", "zip"]


def test_windsail_url_is_canonical_mirror_source():
    look = (ROOT / "sailingsa" / "deploy" / "look_mirror_class_whatsapp.py").read_text()
    apply = (ROOT / "sailingsa" / "deploy" / "apply_mirror_windsail_572.py").read_text()
    doc = (ROOT / "docs" / "MIRROR_NATS_LIVE_MEDIA.md").read_text()
    url = "https://www.windsail.co.za/resultsseries.php?sid=572"
    assert url in look
    assert url in apply
    assert url in doc
    assert "check_windsail" in look
    assert "norm_cell" in apply
    assert "(4.0)" in doc or "discards as parentheses" in doc


def test_windsail_score_and_discard_format():
    import importlib.util

    path = ROOT / "sailingsa" / "deploy" / "apply_mirror_windsail_572.py"
    spec = importlib.util.spec_from_file_location("apply_mirror_windsail_572", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.norm_cell("(4.00)") == "(4.0)"
    assert mod.norm_cell("27.00 DNC") == "27.0 DNC"
    assert mod.norm_cell("(27.00 DNC)") == "(27.0 DNC)"
    assert mod.norm_cell("(17.00 TLE)") == "(17.0 TLE)"
    mini = """
    <p>Sailed:8, Discards:1, To count:7, Ratings:TCF, Scoring system:Appendix A</p>
    <table><tr><td>1st</td><td></td><td>Soul surfer</td><td>Mirror</td><td>70846</td>
    <td>TSC</td><td>Grant Ekermans</td><td>Tba</td><td>1.0000</td>
    <td>2.0</td><td>1.0</td><td>1.0</td><td>(4.00)</td><td>3.0</td><td>1.0</td><td>2.0</td><td>1.0</td>
    <td>15.0</td><td>11.0</td></tr></table>
    """
    series = mod.parse_series(mini)
    assert series["sailed"] == 8
    assert series["discards"] == 1
    assert series["boats"][0]["sail"] == "70846"
    assert series["boats"][0]["races"][3] == "(4.0)"
    sql = mod.apply_sql(series, mod.now_sast())
    assert "(4.0)" in sql
    assert "70846" in sql


def test_looker_grabs_google_results_url():
    import importlib.util

    path = ROOT / "sailingsa" / "deploy" / "look_mirror_class_whatsapp.py"
    spec = importlib.util.spec_from_file_location("look_mirror_class_whatsapp", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    line = (
        '{"group_jid":"27721416961-1634487911@g.us","body":'
        '"Results after 3 races https://docs.google.com/spreadsheets/d/abc/edit"}'
    )
    urls = mod.extract_results_urls(line)
    assert urls == ["https://docs.google.com/spreadsheets/d/abc/edit"]
    skip = mod.extract_results_urls(
        '{"group_jid":"27721416961-1634487911@g.us","body":"https://sailingsa.co.za/regatta/x"}'
    )
    assert skip == []
    windsail = mod.extract_results_urls(
        '{"group_jid":"27721416961-1634487911@g.us","body":'
        '"results https://www.windsail.co.za/resultsseries.php?sid=572"}'
    )
    assert windsail == ["https://www.windsail.co.za/resultsseries.php?sid=572"]


def test_leaderboard_hides_mirror_boat_names():
    src = _js("midmar-leaderboard.js")
    assert "function isMirrorNats()" in src
    assert RID in src
    boat = src.split("function boatHtml(row)")[1].split("function injectCss")[0]
    assert "if (isMirrorNats()) return '';" in boat
    assert (
        '.midmar-lb[data-regatta-id="2026-12-13-ldyc-mirror-nationals"] .midmar-lb-boat{display:none!important;}'
        in src
    )
    media = _js("midmar-live-media.js")
    assert "if (!isSonnetNats() && !isMirrorNats()) loadScript(\"/js/midmar-leaderboard.js" in media


def test_live_roundup_follows_results_and_has_no_duplicate_copy():
    doc = (ROOT / "docs" / "MIRROR_NATS_LIVE_MEDIA.md").read_text()
    agents = (ROOT / "AGENTS.md").read_text()
    assert "When results or images update — all three surfaces" in doc
    assert "update_mirror_live_roundup.py" in doc
    assert "https://sailingsa.co.za/" in doc
    assert "https://sailingsa.co.za/sailing-roundup/issues/2026-12-14/" in doc
    assert "Do not duplicate the podium" in agents or "no second podium" in doc.lower() or "No second podium" in doc
    assert "Hard rule — results / images update all three live surfaces" in agents
    import importlib.util

    path = ROOT / "sailingsa" / "deploy" / "update_mirror_live_roundup.py"
    spec = importlib.util.spec_from_file_location("update_mirror_live_roundup", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ARTICLE_HTML = mod.ARTICLE_HTML
    HEADLINE_8 = mod.HEADLINE_8
    duplication_errors = mod.duplication_errors
    patch_html = mod.patch_html

    assert "eight races" in HEADLINE_8
    assert "led the provisional standings" not in ARTICLE_HTML
    assert ARTICLE_HTML.count("photo-set") == 1
    assert ARTICLE_HTML.count("Grant Ekermans") <= 4
    stub = (
        '<html><head><title>Day 1</title></head><body>'
        '<article class="story story-lead edition-lead" id="sailing-2026-12-14">'
        "<header class=\"story-heading\"><h1>Mirror Nationals Day 1 Results (13 Dec 2026) "
        "– Lake Deneys Yacht Club, Vaal Dam</h1>"
        '<h2 class="edition-headline">old</h2>'
        '<p class="deck">13 December 2026</p></header>'
        "<div class='photo-set hero-support'><figure data-role='hero'>"
        '<img src="media/2026-12-13-ldyc-mirror-nationals-hero.jpg" alt="">'
        "</figure></div>"
        "<div class=\"copy\"><p class='lede'>After three races with no discard, "
        "Grant Ekermans on Soul Surfer leads the 26-boat Mirror fleet on 4 points. "
        "Mark Hawksworth is second on 7, Luke Liebrecht third on 12.</p></div></article>"
        '<article class="story story-photo-led event-story" id="2026-12-13-ldyc-mirror-nationals">'
        "<h2>Grant Ekermans leads after three races at Lake Deneys</h2>"
        "<p>Grant Ekermans led the provisional standings on 4 nett points.</p>"
        "</article></body></html>"
    )
    out = patch_html(stub)
    errs = duplication_errors(out)
    assert errs == [], errs
    assert "eight races" in out
    assert "led the provisional standings" not in out
    assert out.count('src="media/2026-12-13-ldyc-mirror-nationals-hero.jpg"') == 1
    assert ">11</td>" in out
    assert "Day 1 of 3" not in out
    leopard = (
        '<article class="story story-classic event-story" '
        'id="2026-12-12-hbyc-leopard-challenge-leg-4">'
        "<header class=\"story-heading\"><h2>Leopard Challenge Leg 4 2026 won by "
        "Hayden Miller and Timothy Weaving at Hout Bay - HBYC</h2></header>"
        "<div class=\"copy\"><p>Let's Boogie led the seven-boat Hunter 19 fleet "
        "on 8 points after four races. Hyland Storm was second on 10 and Take 3 "
        "third on 11.</p><p>Full results</p></div></article>"
    )
    with_leo = patch_html(stub.replace("</body>", leopard + "</body>"))
    assert "2026-12-12-hbyc-leopard-challenge-leg-4-1st.jpg" in with_leo
    assert with_leo.count("2026-12-12-hbyc-leopard-challenge-leg-4-1st.jpg") == 1
    assert "Let's Boogie led the seven-boat Hunter 19 fleet" in with_leo
    assert duplication_errors(with_leo) == []


def test_landing_roundup_uses_feed_date_line_not_iso():
    src = _js("landing-roundup-cards.js")
    assert "date: (item && item.date_line) || date || (item && item.published_at) || \"\"" in src
    assert "date: date || (item && item.published_at) || \"\"" not in src
    doc = (ROOT / "docs" / "MIRROR_NATS_LIVE_MEDIA.md").read_text()
    assert "14 December 2026" in doc
    script = (ROOT / "sailingsa" / "deploy" / "update_mirror_live_roundup.py").read_text()
    assert 'item["date_line"] = "14 December 2026"' in script
    assert '<p class="deck">14 December 2026</p>' in script
