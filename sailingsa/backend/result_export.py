"""Public results PDF from the live event URL — landscape, clickable, no overlap."""
from __future__ import annotations

import base64
import fcntl
import hashlib
import os
import re
import tempfile
import time
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import Request, urlopen

from sailingsa.backend.regatta_pdf_public_sheet import (
    build_parent_mirror_document,
    extract_parent_fleet_htmls,
    extract_parent_header_html,
    extract_parent_sponsors_html,
    pdf_page_orientation,
)
from sailingsa.backend.regatta_stored_pdf import html_to_pdf, pdf_download_name, pdf_root

SITE = "https://sailingsa.co.za"
_KEEP_ATTRS = ("class", "href", "src", "alt", "title", "colspan", "rowspan", "hidden", "dir")


def _paper_for(rid: str) -> str:
    try:
        from sailingsa.backend.cape_classic_fleet_sheet import is_cape_classic_2026_zvy_event

        if is_cape_classic_2026_zvy_event(rid):
            return "portrait"
    except Exception:
        pass
    return "portrait" if pdf_page_orientation(rid) == "portrait" else "landscape"


def _inline_fragment(html: str, url: str) -> str:
    if not (html or "").strip():
        return ""
    try:
        from bs4 import BeautifulSoup
        from PIL import Image
    except ImportError:
        return html

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select(
        "script,style,iframe,object,embed,form,button,input,video,source,link,base,meta,svg,"
        "#ssa-live-roundup-link,#ssa-regatta-claim-cta,.ssa-regatta-claim-cta,"
        "#midmar-leaderboard,.midmar-lb-host,.site-header,.admin-v10-second-header"
    ):
        tag.decompose()
    images: dict[str, str] = {}
    for t in soup.find_all(True):
        for k in list(t.attrs):
            if k not in _KEEP_ATTRS:
                del t[k]
        if t.name == "img":
            src = urljoin(url, t.get("src") or "")
            if urlsplit(src).netloc != "sailingsa.co.za" or urlsplit(src).scheme != "https":
                t.decompose()
                continue
            if src not in images:
                f = (Path("/var/www/sailingsa") / unquote(urlsplit(src).path).lstrip("/")).resolve()
                root = Path("/var/www/sailingsa")
                if (
                    any(f.is_relative_to(root / folder) for folder in ("artwork", "assets"))
                    and f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
                    and f.is_file()
                ):
                    try:
                        with Image.open(f) as im:
                            im.thumbnail((190, 120))
                            buf = BytesIO()
                            im.save(buf, format="PNG")
                            images[src] = "data:image/png;base64," + base64.b64encode(
                                buf.getvalue()
                            ).decode()
                    except OSError:
                        pass
            t["src"] = images.get(src, src)
        if t.name == "a":
            ref = urljoin(url, t.get("href") or "")
            if urlsplit(ref).scheme in ("http", "https", "mailto", "tel"):
                t["href"] = ref
            else:
                t.attrs.pop("href", None)
    return str(soup)


def document(page: str, url: str, rid: str = "") -> str | None:
    """Event header + fleet table + sponsors. No SSA site header, no zoom-fit."""
    if not page or not re.search(r'class="[^"]*\bfleet-section\b', page or "", flags=re.I):
        return None
    if not re.search(r"<table\b", page or "", flags=re.I):
        return None
    header = _inline_fragment(extract_parent_header_html(page), url)
    fleets = [
        {"html": _inline_fragment(chunk, url)} for chunk in extract_parent_fleet_htmls(page)
    ]
    fleets = [f for f in fleets if f.get("html")]
    if not header or not fleets:
        return None
    sponsors = _inline_fragment(extract_parent_sponsors_html(page), url)
    m = re.search(
        r'class="[^"]*\bregatta-name\b[^"]*"[^>]*>(.*?)</(?:div|h1|span)>',
        page or "",
        flags=re.I | re.S,
    )
    event_name = re.sub(r"<[^>]+>", " ", m.group(1) if m else "")
    event_name = re.sub(r"\s+", " ", event_name).strip() or "Results"
    paper = _paper_for(rid)
    return build_parent_mirror_document(
        header_html=header,
        fleets=fleets,
        orient=paper,
        event_name=event_name,
        sheet_url=url,
        sponsors_html=sponsors,
    )


def response(rid, child, download):
    import fitz
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    if any(x in (".", "..") or "/" in x or "\\" in x or len(x) > 250 for x in (rid, child or "")):
        raise HTTPException(404)
    path = "/regatta/" + quote(rid, safe="-._~")
    if child:
        path += "/class-" + quote(child, safe="-._~")
    req = Request(
        "http://127.0.0.1:8000" + path,
        headers={
            "Host": "sailingsa.co.za",
            "X-Forwarded-Proto": "https",
            "Cache-Control": "no-cache",
            "User-Agent": "SailingSA-public-print",
        },
    )
    try:
        with urlopen(req, timeout=7) as r:
            page = r.read().decode("utf8", "replace")
    except HTTPError as e:
        if e.code == 404:
            return None
        raise
    doc = document(page, SITE + path, rid)
    if not doc:
        return None
    root = pdf_root() / "_landscape" / hashlib.sha256(path.encode()).hexdigest()
    root.mkdir(parents=True, exist_ok=True)
    target = root / (hashlib.sha256(doc.encode()).hexdigest() + ".pdf")
    paper = _paper_for(rid)
    with (root.parent / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not target.is_file() or target.stat().st_size < 500:
            with tempfile.TemporaryDirectory(dir=root) as work:
                tmp = Path(work) / "raw.pdf"
                html_to_pdf(doc, tmp, timeout_sec=20)
                with fitz.open(tmp) as pdf:
                    url = SITE + path
                    for pdf_page in pdf:
                        width, height = pdf_page.rect.width, pdf_page.rect.height
                        if paper == "landscape" and width < height:
                            raise RuntimeError("unexpected portrait export")
                        size = min(8, (width - 52) / max(fitz.get_text_length(url), 1))
                        length = fitz.get_text_length(url, fontsize=size)
                        left = (width - length) / 2
                        pdf_page.draw_line(
                            (23, height - 31),
                            (width - 23, height - 31),
                            color=(0.48, 0.57, 0.66),
                            width=0.45,
                        )
                        pdf_page.insert_text(
                            (left, height - 17), url, fontsize=size, color=(0.06, 0.27, 0.52)
                        )
                        pdf_page.insert_link(
                            dict(
                                kind=fitz.LINK_URI,
                                uri=url,
                                **{"from": fitz.Rect(left, height - 28, left + length, height - 12)},
                            )
                        )
                    out = Path(work) / "finished.pdf"
                    pdf.save(out, garbage=3, deflate=True)
                os.replace(out, target)
            for old in root.parent.glob("*/*.pdf"):
                try:
                    if old != target and old.stat().st_mtime < time.time() - 21600:
                        old.unlink(missing_ok=True)
                except OSError:
                    pass
            for old in root.glob("*.pdf"):
                if old != target and old.stat().st_mtime < time.time() - 900:
                    old.unlink(missing_ok=True)
    disp = "attachment" if download else "inline"
    filename = re.sub("[^a-zA-Z0-9_.-]", "-", pdf_download_name(rid, child))
    return FileResponse(
        target,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disp}; filename="{filename}"',
            "Cache-Control": "no-store, must-revalidate",
            "X-Robots-Tag": "noindex, nofollow",
        },
    )
