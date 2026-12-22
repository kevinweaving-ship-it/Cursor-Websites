#!/usr/bin/env python3
"""Read-only, anonymous Markdown representations of canonical SailingSA pages."""
import html
import os
import re
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import httpx
from lxml import html as lh

SITE = "https://sailingsa.co.za"
WEBROOT = Path(os.environ.get("SSA_WEBROOT", "/var/www/sailingsa"))
PORT = int(os.environ.get("SSA_MD_PORT", "8197"))
MAX_HTML = 10 * 1024 * 1024
MAX_OUTPUT = 2 * 1024 * 1024
TTL, INDEX_TTL = 45, 60
MAX_CACHE = 128
PRIVATE = re.compile(r"^/(?:api|admin|auth|login|signup|profiles|internal|dev(?:-?\d+)?|test)(?:[./-]|$)", re.I)
SYSTEM = re.compile(r"(?:^|[\s_-])(?:modal|dialog|login|signup|auth|claim|cookie-banner|cookie-consent|drawer|toast|overlay)(?:$|[\s_-])", re.I)
NO_CONTENT = {"script", "style", "template", "noscript", "svg", "canvas", "iframe",
              "form", "input", "select", "button", "textarea", "nav", "footer", "aside",
              "audio", "video", "source", "picture", "link", "meta"}
BLOCK = {"div", "p", "section", "article", "main", "header", "figure", "figcaption", "blockquote", "details", "summary"}
INDEX = {}
INDEX_TIME = 0.0
INDEX_LOCK = threading.Lock()
CACHE = OrderedDict()
CACHE_LOCK = threading.Lock()
SLOTS = threading.BoundedSemaphore(2)
CLIENT = httpx.Client(timeout=httpx.Timeout(15.0, connect=4.0), follow_redirects=False,
                      limits=httpx.Limits(max_connections=2, max_keepalive_connections=2),
                      trust_env=False, headers={"User-Agent": "SailingSA-Markdown/1.0", "Accept": "text/html"})


def allowed_path(path):
    return path.startswith("/") and not PRIVATE.match(path) and not any(
        x in path for x in ("..", "\\", "//", "%2f", "%2F", "%5c", "%5C", "\x00"))


def canonical_path(url):
    u = urlsplit(url)
    return u.path or "/" if u.scheme == "https" and u.netloc == "sailingsa.co.za" and not u.query and not u.fragment and allowed_path(u.path or "/") else None


def sitemap_index():
    global INDEX, INDEX_TIME
    with INDEX_LOCK:
        now = time.monotonic()
        if INDEX and now - INDEX_TIME < INDEX_TTL:
            return INDEX
        try:
            root = ElementTree.parse(WEBROOT / "sitemap.xml").getroot()
            paths = {}
            for loc in root.iter():
                if loc.tag.rsplit("}", 1)[-1] != "loc" or not loc.text:
                    continue
                p = canonical_path(loc.text.strip())
                if not p or not re.fullmatch(r"/sitemap-[a-z0-9-]+\.xml", p):
                    continue
                for entry in ElementTree.parse(WEBROOT / p[1:]).getroot().iter():
                    if entry.tag.rsplit("}", 1)[-1] != "loc" or not entry.text:
                        continue
                    path = canonical_path(entry.text.strip())
                    if path and not path.endswith((".xml", ".pdf", ".json", ".md")):
                        paths[path] = entry.text.strip()
            if len(paths) < 10 or "/" not in paths:
                raise ValueError("empty sitemap inventory")
            INDEX, INDEX_TIME = paths, now
        except (OSError, ValueError, ElementTree.ParseError):
            if not INDEX:
                raise
        return INDEX


def md_path(path):
    return path + "index.md" if path.endswith("/") else path + ".md"


def source_path(path):
    if path.endswith("/index.md"):
        return path[:-8]
    if path.endswith(".md"):
        return path[:-3]
    return path


def collapse(s):
    return re.sub(r"\s+", " ", s or "").strip()


def esc(s):
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", collapse(s))


def clean_url(href, source):
    if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
        return None
    u = urlsplit(urljoin(source, href))
    if u.scheme not in ("http", "https") or u.username or u.password:
        return None
    if u.netloc.lower() in ("sailingsa.co.za", "www.sailingsa.co.za"):
        if not allowed_path(u.path or "/"):
            return None
        return SITE + (u.path or "/") + (("#" + u.fragment) if u.fragment else "")
    # External reference links are retained, but not query tokens.
    return u._replace(query="", fragment="").geturl()


def remove_noise(root):
    for el in list(root.iter()):
        if not isinstance(el.tag, str) or el is root or el.getparent() is None:
            continue
        ident = (el.get("id", "") + " " + el.get("class", "")).lower()
        style = el.get("style", "").replace(" ", "").lower()
        hidden = (el.get("hidden") is not None or el.get("aria-hidden") == "true"
                  or "display:none" in style or "visibility:hidden" in style
                  or (el.tag == "dialog" and el.get("open") is None)
                  or el.get("role") == "dialog" or el.get("type") == "hidden")
        if el.tag in NO_CONTENT or hidden or SYSTEM.search(ident):
            el.drop_tree()


def contents(el, source):
    pieces = [esc(el.text)]
    for ch in el:
        if isinstance(ch.tag, str):
            pieces.append(render(ch, source))
        pieces.append(esc(ch.tail))
    return " ".join(x for x in pieces if x)


def table(el, source):
    rows = []
    for tr in el.xpath(".//tr"):
        if next(tr.iterancestors("table"), None) is not el:
            continue
        cells = tr.xpath("./th|./td")
        if not cells:
            continue
        vals = []
        for cell in cells:
            val = collapse(contents(cell, source)).replace("|", r"\|")
            vals.append(val)
            try:
                vals.extend([""] * min(30, max(0, int(cell.get("colspan", "1")) - 1)))
            except ValueError:
                pass
        rows.append((any(cell.tag == "th" for cell in cells), vals))
    if not rows:
        return ""
    width = max(len(r) for _, r in rows)
    # Use an explicit, neutral header if the original table does not provide one.
    has_header = rows[0][0]
    head = rows[0][1] if has_header else ["Column " + str(i+1) for i in range(width)]
    def line(r):
        return "| " + " | ".join(r + [""] * (width-len(r))) + " |"
    return "\n\n" + "\n".join([line(head), line(["---"] * width)] +
        [line(r) for _, r in rows[int(has_header):]]) + "\n\n"


def render(el, source):
    tag = el.tag
    if tag == "table":
        return table(el, source)
    if tag == "img":
        # Image alt text is useful, but do not duplicate logos and user avatars.
        return ""
    if tag == "br":
        return "\n"
    if tag == "hr":
        return "\n\n---\n\n"
    if tag == "pre":
        return "\n\n```\n" + el.text_content().strip().replace("```", "`` `") + "\n```\n\n"
    v = contents(el, source)
    if not v.strip():
        return ""
    if tag == "a":
        url = clean_url(el.get("href"), source)
        return f"[{v.strip()}]({url.replace('(', '%28').replace(')', '%29')})" if url else v
    if tag in {"b", "strong"}:
        return "**" + v.strip() + "**"
    if tag in {"em", "i"}:
        return "*" + v.strip() + "*"
    if re.fullmatch(r"h[1-6]", tag):
        return "\n\n" + "#" * int(tag[1]) + " " + collapse(v) + "\n\n"
    if tag == "li":
        return "\n- " + v.strip()
    if tag in {"ul", "ol"}:
        return "\n\n" + v.strip() + "\n\n"
    if tag in BLOCK:
        return "\n\n" + v.strip() + "\n\n"
    return v


def convert(data, source):
    doc = lh.fromstring(data, parser=lh.HTMLParser(encoding="utf-8", no_network=True))
    title = collapse(" ".join(doc.xpath("//title/text()"))) or "SailingSA"
    descr = collapse(" ".join(doc.xpath("//meta[translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='description']/@content")))
    remove_noise(doc)
    # Select the public content surface; never scrape application state or APIs.
    candidates = doc.xpath("//div[contains(concat(' ',normalize-space(@class),' '),' regatta-page ')]")
    if not candidates:
        candidates = [n for n in doc.xpath("//main|//*[@role='main']") if collapse(n.text_content())]
    if not candidates:
        candidates = [n for n in doc.xpath("//article") if collapse(n.text_content())]
    rendered = []
    seen = set()
    for n in candidates:
        if any(a in candidates for a in n.iterancestors()):
            continue
        value = render(n, source).strip()
        if value and value not in seen:
            seen.add(value)
            rendered.append(value)
    # SEO metadata is public. On JS/sign-in-only pages do not fetch anything behind the gate.
    body = "\n\n".join(rendered)
    heading = esc(title)
    if body.startswith("# "):
        out = body
        if descr:
            out = out + "\n\n**Public page summary:** " + esc(descr)
    else:
        out = "# " + heading + "\n\n" + (esc(descr) + "\n\n" if descr else "") + body
    if not body:
        out += "\n\nOnly the public page summary is available in the anonymous HTML. See the original page for interactive or sign-in content."
    out += "\n\nSource: " + source + "\n"
    out = re.sub(r"\n[ \t]+", "\n", out)
    out = re.sub(r"\n{3,}", "\n\n", out).strip() + "\n"
    encoded = out.encode("utf-8")
    if len(encoded) > MAX_OUTPUT:
        raise ValueError("markdown output exceeds limit")
    return encoded


def upstream(url):
    # No credentials, redirects, cookies, forwarded user headers, JS or private API access.
    with CLIENT.stream("GET", url, headers={"Cookie": ""}) as r:
        if r.status_code != 200:
            return r.status_code, None
        if not r.headers.get("Content-Type", "").lower().startswith("text/html"):
            return 415, None
        data = bytearray()
        for chunk in r.iter_bytes():
            data.extend(chunk)
            if len(data) > MAX_HTML:
                raise ValueError("HTML exceeds limit")
        return 200, bytes(data)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "SailingSA-Markdown"
    def log_message(self, fmt, *args):
        # Avoid logging arbitrary query parameters.
        pass

    def respond(self, status, data=b"", canonical=None, retry=None):
        self.send_response(status)
        self.send_header("Content-Type", "text/markdown; charset=utf-8" if status == 200 else "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=45" if status == 200 else "no-store")
        self.send_header("Vary", "Accept")
        if urlsplit(self.path).path.endswith(".md"):
            self.send_header("X-Robots-Tag", "noindex, follow")
        self.send_header("X-Content-Type-Options", "nosniff")
        if canonical:
            self.send_header("Link", f'<{canonical}>; rel="canonical", </llms.txt>; rel="describedby"')
        if retry:
            self.send_header("Retry-After", str(retry))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            parsed = urlsplit(self.path)
            if parsed.netloc or parsed.scheme or parsed.query or parsed.fragment or not allowed_path(parsed.path):
                return self.respond(404, b"Not found\n")
            path = source_path(parsed.path)
            if not allowed_path(path):
                return self.respond(404, b"Not found\n")
            canonical = sitemap_index().get(path)
            if not canonical:
                return self.respond(404, b"Not a canonical public SailingSA page\n")
            if parsed.path.endswith(".md") and parsed.path != md_path(path):
                self.send_response(308)
                self.send_header("Location", md_path(path))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            with CACHE_LOCK:
                cached = CACHE.get(path)
                if cached and time.monotonic() - cached[0] < TTL:
                    CACHE.move_to_end(path)
                    return self.respond(200, cached[1], canonical)
            if not SLOTS.acquire(blocking=False):
                return self.respond(429, b"Please retry shortly\n", retry=5)
            try:
                status, raw = upstream(canonical)
                if status != 200:
                    return self.respond(404 if status in (301,302,307,308,404,410) else 503, b"Public HTML unavailable\n", retry=30 if status >= 500 else None)
                result = convert(raw, canonical)
                with CACHE_LOCK:
                    CACHE[path] = (time.monotonic(), result)
                    CACHE.move_to_end(path)
                    while len(CACHE) > MAX_CACHE or sum(len(v[1]) for v in CACHE.values()) > 8*1024*1024:
                        CACHE.popitem(last=False)
                return self.respond(200, result, canonical)
            finally:
                SLOTS.release()
        except (OSError, ValueError, httpx.HTTPError, ElementTree.ParseError):
            try:
                return self.respond(503, b"Markdown temporarily unavailable\n", retry=30)
            except OSError:
                pass

if __name__ == "__main__":
    sitemap_index()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
