"""Our curated A4 results PDFs — the product, not the SAS source file.

This is the standard SailingSA sheet: same format every event. SAS uploads
(PDF/PNG/XLS/photo) are ingest only. Print / save / download / share must
open these files.

Each event keeps a parent PDF with **every fleet**; each child URL keeps a PDF of **that fleet only**.
Orientation is portrait for Cape Classic (URL truth — the grid fits P).
Other events: portrait unless any table is wider than A4 portrait (194mm).
A fleet is never split across pages: if it will not fit the leftover space,
the whole fleet (header + table) moves to the next page.

Closed events: store and fetch. Live events store too, and rebuild only when the Event URL fingerprint diffs.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Iterable, Optional

from sailingsa.backend.regatta_print_compact_css import (
    PRINT_A4_PORTRAIT_CONTENT_MM,
    PRINT_DOCUMENT_CSS,
    print_orientation_for_tables,
)

PDF_URL_SUFFIX = "/results.pdf"
_SITE = "https://sailingsa.co.za"
# Circular favicon, inverted (navy disc / white sail) — readable on the white PDF header.
_SSA_FAVICON_INVERT = "/assets/logos/Live/mark-on-color-512.png"
_SSA_LOGO = _SSA_FAVICON_INVERT
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def abs_asset_url(src: str) -> str:
    """Make sheet image URLs fetchable from Chrome's file:// print."""
    from urllib.parse import quote, unquote

    s = (src or "").strip()
    if not s or s.startswith("data:"):
        return s
    if s.startswith("//"):
        return "https:" + s
    if s.startswith("http://") or s.startswith("https://"):
        return s
    # PDF_ABS_ASSET_QUERY_v1
    from urllib.parse import urlsplit
    raw = s if s.startswith("/") else "/" + s
    parts = urlsplit("https://local" + raw)
    path = unquote(parts.path)
    enc = "/".join(quote(part, safe=".-_~") for part in path.split("/"))
    if not enc.startswith("/"):
        enc = "/" + enc
    out = _SITE.rstrip("/") + enc
    if parts.query:
        out += "?" + parts.query
    if parts.fragment:
        out += "#" + parts.fragment
    return out


def rewrite_print_images(html: str) -> str:
    def _src(m: re.Match) -> str:
        return f"{m.group(1)}{abs_asset_url(m.group(2))}{m.group(3)}"

    html = re.sub(r"""(src=["'])([^"']+)(["'])""", _src, html or "", flags=re.I)
    html = re.sub(r"""\sloading=["']lazy["']""", "", html, flags=re.I)
    return html


def rewrite_print_hrefs(html: str) -> str:
    """file:// Chrome print needs absolute https:// links or clicks go nowhere."""

    def _href(m: re.Match) -> str:
        raw = (m.group(2) or "").strip()
        if not raw or raw.startswith("#") or raw.lower().startswith("javascript:"):
            return m.group(0)
        return f"{m.group(1)}{abs_asset_url(raw)}{m.group(3)}"

    return re.sub(r"""(href=["'])([^"']+)(["'])""", _href, html or "", flags=re.I)


def pdf_root() -> Path:
    env = (os.environ.get("SSA_REGATTA_PDF_DIR") or "").strip()
    if env:
        return Path(env)
    live = Path("/var/www/sailingsa/data/regatta-pdfs")
    if live.parent.is_dir():
        return live
    return Path(__file__).resolve().parents[2] / "data" / "regatta-pdfs"


def pdf_rel_url(slug: str, class_slug: Optional[str] = None) -> str:
    slug = (slug or "").strip().strip("/")
    if class_slug:
        return f"/regatta/{slug}/class-{class_slug}{PDF_URL_SUFFIX}"
    return f"/regatta/{slug}{PDF_URL_SUFFIX}"


def pdf_abs_path(slug: str, class_slug: Optional[str] = None) -> Path:
    slug = (slug or "").strip().strip("/")
    if class_slug:
        return pdf_root() / slug / f"class-{class_slug}.pdf"
    return pdf_root() / slug / "results.pdf"


def pdf_download_name(slug: str, class_slug: Optional[str] = None) -> str:
    slug = (slug or "").strip().strip("/")
    if class_slug:
        return f"{slug}-class-{class_slug}.pdf"
    return f"{slug}.pdf"


def _lock_for(slug: str) -> threading.Lock:
    with _LOCKS_GUARD:
        lock = _LOCKS.get(slug)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[slug] = lock
        return lock


def kinds_from_fleet_html(html: str) -> list[str]:
    kinds: list[str] = []
    for attrs, inner in re.findall(r"<th([^>]*)>(.*?)</th>", html or "", flags=re.I | re.S):
        cls_m = re.search(r'class="([^"]*)"', attrs or "", flags=re.I)
        cls = cls_m.group(1) if cls_m else ""
        txt = re.sub(r"<[^>]+>", "", inner or "")
        txt = re.sub(r"\s+", " ", txt).strip().lower()
        if "class-col" in cls or txt == "class":
            kinds.append("class")
        elif "race-col" in cls or re.match(r"^r\d+$", txt):
            kinds.append("race")
        elif "helm-col" in cls or txt == "helm":
            kinds.append("helm")
        elif "crew-col" in cls or txt == "crew":
            kinds.append("crew")
        elif "sail-col" in cls or txt in {"sail no", "sail", "sailno"}:
            kinds.append("sail")
        elif "club-col" in cls or txt == "club":
            kinds.append("club")
        elif "rank-col" in cls or txt == "rank":
            kinds.append("rank")
        elif "total-col" in cls or txt == "total":
            kinds.append("total")
        elif "nett-col" in cls or txt == "nett":
            kinds.append("nett")
        elif "disc-col" in cls or txt in {"disc", "discard"}:
            kinds.append("disc")
        elif "boat-name-col" in cls or txt in {"boat name", "boat"}:
            kinds.append("boat")
        elif "wc-meta-col" in cls or txt in {
            "age",
            "bow",
            "bow no",
            "jib",
            "jib no",
            "hull",
            "hull no",
        }:
            kinds.append("meta")
        else:
            kinds.append("other")
    return kinds


def orientation_from_fleet_htmls(fleet_htmls: Iterable[str]) -> str:
    tables = [kinds_from_fleet_html(h) for h in fleet_htmls]
    tables = [t for t in tables if t]
    return print_orientation_for_tables(tables)


def _add_fleet_class(html: str, extra: str) -> str:
    extra = extra.strip()
    if not extra or not html:
        return html

    def _repl(m: re.Match) -> str:
        cls = m.group(1)
        if extra in cls.split():
            return m.group(0)
        return f'class="{cls} {extra}"'

    return re.sub(r'class="([^"]*fleet-section[^"]*)"', _repl, html, count=1, flags=re.I)


def paginate_fleet_htmls(fleets: list[dict], orient: str) -> list[dict]:
    """URL sizes. Never shrink a fleet. If leftover space is too small,
    the whole fleet starts on the next page. A fleet taller than one page
    continues — Chrome must not scale the sheet.
    """
    page_mm = 175 if orient == "landscape" else 220
    row_mm = 5.2 if orient == "landscape" else 6.8
    used = 36.0
    out: list[dict] = []
    for i, fleet in enumerate(fleets):
        item = dict(fleet)
        html = item.get("html") or ""
        n_rows = int(item.get("n_rows") or 0)
        compact = "rs-compact-row-logos" in html
        rm = (7.2 if orient != "landscape" else row_mm) if compact else row_mm
        hdr = 28.0 if compact else 18.0
        h = hdr + n_rows * rm
        if i > 0 and used + h > page_mm:
            html = _add_fleet_class(html, "ssa-print-new-page")
            used = h
        else:
            used += h
        item["html"] = html
        out.append(item)
    return out


def build_print_document(
    *,
    event_name: str,
    host: str,
    status_line: str,
    sheet_url: str,
    fleets: list[dict],
    orient: str,
    left_logo: str = "",
    right_logo: str = "",
    left_href: str = "",
    right_href: str = "",
    host_href: str = "",
    header_html: str = "",
) -> str:
    name = escape(event_name or "")
    host_s = escape(host or "")
    status_s = escape(status_line or "")
    url_s = escape(sheet_url or "")
    raw_left = (left_logo or "").strip() or _SSA_FAVICON_INVERT
    left_src = abs_asset_url(raw_left)
    right_src = abs_asset_url(right_logo) if (right_logo or "").strip() else ""
    left_alt = "Hunter 19" if "hunter-19" in raw_left.lower() else (
        "SailingSA" if "mark-on-color" in raw_left.lower() else ""
    )
    left_img = (
        f'<img src="{escape(left_src)}" alt="{escape(left_alt)}" '
        'class="regatta-header-logo-img regatta-header-left-logo-img" />'
    )
    left_go = abs_asset_url((left_href or "").strip() or (sheet_url or ""))
    if left_go:
        left_img = (
            f'<a class="regatta-header-logo-link" href="{escape(left_go)}">{left_img}</a>'
        )
    right_img = (
        f'<img src="{escape(right_src)}" alt="" class="regatta-header-club-logo-img" />'
        if right_src
        else ""
    )
    right_go = abs_asset_url((right_href or "").strip())
    if right_img and right_go:
        right_img = (
            f'<a class="regatta-header-logo-link" href="{escape(right_go)}">{right_img}</a>'
        )
    left = f'<div class="regatta-header-logo-col">{left_img}</div>'
    right = f'<div class="regatta-header-club-logo-col">{right_img}</div>'
    name_html = f'<a class="regatta-name-link" href="{url_s}">{name}</a>' if url_s else name
    host_go = abs_asset_url((host_href or right_href or "").strip())
    host_html = (
        f'Host: <a href="{escape(host_go)}">{host_s}</a>' if host_go else f"Host: {host_s}"
    )
    if (header_html or "").strip():
        header = header_html.strip()
    else:
        header = (
            '<div class="regatta-header-wrap"><div class="header">'
            f"{left}"
            '<div class="regatta-header-main-col">'
            f'<div class="regatta-name">{name_html}</div>'
            f'<div class="host-club">{host_html}</div>'
            f'<div class="status-line">{status_s}</div>'
            "</div>"
            f"{right}"
            "</div></div>"
        )
    body = "".join(f.get("html") or "" for f in fleets)
    footer = (
        f'<div class="ssa-print-page-footer"><a class="ssa-print-footer-name" href="{url_s}">{name}</a>'
        f'<a class="ssa-print-footer-url" href="{url_s}">{url_s}</a></div>'
    )
    css = PRINT_DOCUMENT_CSS.replace("A4 portrait", f"A4 {orient}")
    body = rewrite_print_hrefs(rewrite_print_images(body))
    header = rewrite_print_hrefs(rewrite_print_images(header))
    footer = rewrite_print_hrefs(footer)
    return (
        "<!DOCTYPE html><html class=\"ssa-print-"
        f'{orient}" data-ssa-print-orient="{orient}">'
        '<head><meta charset="UTF-8">'
        f'<base href="{_SITE}/">'
        f"<title>{name}</title><style>{css}</style></head>"
        f'<body class="ssa-print-doc">{header}{body}{footer}</body></html>'
    )


def find_chrome() -> Optional[str]:
    env = (os.environ.get("SSA_CHROME") or "").strip()
    candidates = [
        env,
        "/opt/google/chrome/chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/google-chrome",
        "google-chrome-stable",
        "google-chrome",
        "chromium",
        "chromium-browser",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for c in candidates:
        if not c:
            continue
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
        found = shutil.which(c)
        if found:
            return found
    return None


def html_to_pdf(html: str, dest: Path, timeout_sec: int = 90) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("Chrome/Chromium is required to write results PDFs")
    with tempfile.TemporaryDirectory(prefix="ssa-regatta-pdf-") as td:
        src = Path(td) / "sheet.html"
        tmp_pdf = Path(td) / "sheet.pdf"
        src.write_text(html, encoding="utf-8")
        user_data = Path(td) / "chrome-user"
        user_data.mkdir(parents=True, exist_ok=True)
        cmd = [
            chrome,
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-extensions",
            "--no-pdf-header-footer",
            "--hide-scrollbars",
            "--prefer-css-page-size",
            "--run-all-compositor-stages-before-draw",
            f"--user-data-dir={user_data}",
            f"--timeout={max(5000, int(timeout_sec * 1000))}",
            f"--print-to-pdf={tmp_pdf}",
            src.resolve().as_uri(),
        ]
        env = os.environ.copy()
        home = Path(td) / "home"
        home.mkdir(parents=True, exist_ok=True)
        env["HOME"] = str(home)
        env["XDG_CONFIG_HOME"] = str(home / ".config")
        env["XDG_CACHE_HOME"] = str(home / ".cache")
        tmpdir = Path(td) / "tmp"
        tmpdir.mkdir(parents=True, exist_ok=True)
        env["TMPDIR"] = str(tmpdir)
        env["TMP"] = str(tmpdir)
        env["TEMP"] = str(tmpdir)
        env["PATH"] = "/usr/bin:/bin:" + (env.get("PATH") or "")
        chrome_bin = "/opt/google/chrome/chrome"
        if os.path.isfile(chrome_bin) and os.access(chrome_bin, os.X_OK):
            cmd[0] = chrome_bin
        err_path = Path(td) / "chrome.err"
        err_f = open(err_path, "wb")
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=err_f, env=env)
        deadline = timeout_sec
        waited = 0.0
        last_sz = -1
        stable = 0
        while waited < deadline:
            if tmp_pdf.is_file():
                sz = tmp_pdf.stat().st_size
                if sz >= 500 and sz == last_sz:
                    stable += 1
                    if stable >= 5:
                        break
                else:
                    stable = 0
                last_sz = sz
            if proc.poll() is not None:
                break
            time.sleep(0.2)
            waited += 0.2
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
        try:
            err_f.close()
        except Exception:
            pass
        if not tmp_pdf.is_file() or tmp_pdf.stat().st_size < 500:
            err_txt = ""
            try:
                err_txt = err_path.read_text(encoding="utf-8", errors="replace")[-800:]
            except Exception:
                pass
            raise RuntimeError("Chrome did not write a results PDF" + (f": {err_txt}" if err_txt else ""))
        os.replace(tmp_pdf, dest)
    return dest


@dataclass
class WrittenPdfs:
    slug: str
    orient: str
    parent: Path
    children: dict[str, Path]


def write_event_pdfs(
    *,
    slug: str,
    event_name: str,
    host: str,
    status_line: str,
    sheet_url: str,
    fleets: list[dict],
    left_logo: str = "",
    right_logo: str = "",
) -> WrittenPdfs:
    slug = (slug or "").strip()
    if not slug:
        raise ValueError("slug required")
    header_html = ""
    style_html = ""
    sponsors_html = ""
    def _prep_cc_print_html(html: str, fleet: dict) -> str:
        # CC_PRINT_HEADER_SCORE_v1
        h = rewrite_print_images(html or "")
        try:
            from sailingsa.backend.cape_classic_fleet_sheet import (
                is_cape_classic_2026_zvy_event,
                split_plain_race_code_spans,
                print_header_links_to_event_child,
            )
        except Exception:
            return h
        if not is_cape_classic_2026_zvy_event(slug):
            return h
        h = split_plain_race_code_spans(h)
        child = (fleet.get("pdf_slug") or "").strip()
        if child:
            href = child if str(child).startswith("/regatta/") else "/regatta/" + child
            h = print_header_links_to_event_child(h, href)
        return h

    try:
        from sailingsa.backend.regatta_pdf_public_sheet import apply_parent_truth_to_pdf, pdf_page_orientation
        packet = apply_parent_truth_to_pdf(
            slug,
            fleets=fleets,
            left_logo=left_logo or "",
            right_logo=right_logo or "",
            event_name=event_name or "",
            host=host or "",
            status_line=status_line or "",
        )
        fleets = packet["fleets"]
        left_logo = packet["left_logo"] or left_logo
        right_logo = packet["right_logo"] or right_logo
        event_name = packet["event_name"] or event_name
        host = packet["host"] or host
        status_line = packet["status_line"] or status_line
        header_html = packet.get("header_html") or ""
        style_html = packet.get("style_html") or style_html
        sponsors_html = packet.get("sponsors_html") or sponsors_html
    except Exception:
        try:
            from sailingsa.backend.regatta_pdf_public_sheet import sanitize_public_fleet_html
            fleets = [dict(f, html=sanitize_public_fleet_html(f.get("html") or "", left_logo or "")) for f in fleets]
        except Exception:
            pass
    fleets = [dict(f, html=_prep_cc_print_html(f.get("html") or "", f)) for f in fleets]
    htmls = [f.get("html") or "" for f in fleets]
    if slug == "2026-09-19-hmyc-midmar-cup":
        left_logo = "/artwork/Class Logo/Hunter-19-Class-Logo.png"
        left_href = "/class/hunter-19"
        right_href = "/club/hmyc"
        host_href = "/club/hmyc"
    else:
        left_href = ""
        right_href = ""
        host_href = ""
        m = re.search(r"/Club Logo/([^/.]+)", right_logo or "", flags=re.I)
        if m:
            right_href = "/club/" + m.group(1).lower()
            host_href = right_href
    try:
        from sailingsa.backend.cape_classic_fleet_sheet import is_cape_classic_2026_zvy_event
        cc_portrait = is_cape_classic_2026_zvy_event(slug)
    except Exception:
        cc_portrait = False
    try:
        from sailingsa.backend.regatta_pdf_public_sheet import apply_parent_truth_to_pdf, pdf_page_orientation
        packet = apply_parent_truth_to_pdf(
            slug,
            fleets=fleets,
            left_logo=left_logo or "",
            right_logo=right_logo or "",
            event_name=event_name or "",
            host=host or "",
            status_line=status_line or "",
        )
        if packet.get("left_logo"):
            left_logo = packet["left_logo"]
        if packet.get("right_logo"):
            right_logo = packet["right_logo"]
        if packet.get("event_name"):
            event_name = packet["event_name"]
        if packet.get("host"):
            host = packet["host"]
        if packet.get("status_line"):
            status_line = packet["status_line"]
        if packet.get("header_html"):
            header_html = packet["header_html"]
        if packet.get("style_html"):
            style_html = packet["style_html"]
        if packet.get("sponsors_html"):
            sponsors_html = packet["sponsors_html"]
        if packet.get("fleets"):
            fleets = packet["fleets"]
    except Exception:
        pass
    # Landscape so every column fits without squash. Cape Classic stays portrait (URL truth).
    parent_orient = pdf_page_orientation(slug)
    orient = "portrait" if (cc_portrait or parent_orient == "portrait") else "landscape"
    parent_fleets = paginate_fleet_htmls(fleets, orient)
    sheet = sheet_url or f"https://sailingsa.co.za/regatta/{slug}"
    if header_html:
        from sailingsa.backend.regatta_pdf_public_sheet import build_parent_mirror_document
        parent_html = build_parent_mirror_document(
            header_html=header_html,
            fleets=parent_fleets,
            orient=orient,
            event_name=event_name,
            style_html=style_html,
            sheet_url=sheet,
            sponsors_html=sponsors_html,
        )
    else:
        parent_html = build_print_document(
            event_name=event_name,
            host=host,
            status_line=status_line,
            sheet_url=sheet,
            fleets=parent_fleets,
            orient=orient,
            left_logo=left_logo,
            right_logo=right_logo,
            left_href=left_href,
            right_href=right_href,
            host_href=host_href,
            header_html=header_html,
        )
    children: dict[str, Path] = {}
    with _lock_for(slug):
        parent_path = pdf_abs_path(slug)
        html_to_pdf(parent_html, parent_path)
        write_child_pdfs = len(fleets) >= 2
        if not write_child_pdfs:
            for leftover in parent_path.parent.glob("class-*.pdf"):
                try:
                    leftover.unlink()
                except Exception:
                    pass
        for fleet in fleets:
            if not write_child_pdfs:
                break
            cslug = (fleet.get("class_slug") or "").strip()
            pdf_slug = (fleet.get("pdf_slug") or "").strip()
            child_html_src = fleet.get("html") or ""
            if not child_html_src or not (cslug or pdf_slug):
                continue
            child_orient = "portrait" if (cc_portrait or parent_orient == "portrait") else "landscape"
            child_fleets = paginate_fleet_htmls([fleet], child_orient)

            def _write_child(url: str, dest: Path, key: str) -> None:
                if header_html:
                    from sailingsa.backend.regatta_pdf_public_sheet import build_parent_mirror_document
                    html = build_parent_mirror_document(
                        header_html=header_html,
                        fleets=child_fleets,
                        orient=child_orient,
                        event_name=event_name,
                        style_html=style_html,
                        sheet_url=url,
                        sponsors_html=sponsors_html,
                    )
                else:
                    html = build_print_document(
                        event_name=event_name,
                        host=host,
                        status_line=status_line,
                        sheet_url=url,
                        fleets=child_fleets,
                        orient=child_orient,
                        left_logo=left_logo,
                        right_logo=right_logo,
                        left_href=left_href,
                        right_href=right_href,
                        host_href=host_href,
                        header_html=header_html,
                    )
                html_to_pdf(html, dest)
                children[key] = dest

            if cslug:
                _write_child(
                    f"https://sailingsa.co.za/regatta/{slug}/class-{cslug}",
                    pdf_abs_path(slug, cslug),
                    cslug,
                )
            if pdf_slug and pdf_slug != slug:
                _write_child(
                    f"https://sailingsa.co.za/regatta/{pdf_slug}",
                    pdf_abs_path(pdf_slug),
                    pdf_slug,
                )
    return WrittenPdfs(slug=slug, orient=orient, parent=parent_path, children=children)


if __name__ == "__main__":
    compact = '<div class="fleet-section rs-compact-row-logos">x</div>'
    a, b, c = paginate_fleet_htmls(
        [
            {"html": compact, "n_rows": 4},
            {"html": compact, "n_rows": 19},
            {"html": compact, "n_rows": 40},
        ],
        "portrait",
    )
    assert "ssa-print-new-page" not in (a["html"] or "")
    assert "ssa-print-new-page" in (b["html"] or ""), "Extra at URL size starts page 2"
    assert "ssa-print-new-page" in (c["html"] or ""), "a fleet that will not fit must move"
    print("ok")

