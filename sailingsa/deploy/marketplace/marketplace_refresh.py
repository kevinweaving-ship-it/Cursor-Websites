"""Append verified public sailing adverts to the existing static Marketplace."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
from difflib import SequenceMatcher
import fcntl
import hashlib
import html
from io import BytesIO
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import tempfile
import time
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from PIL import Image, ImageOps

UA = "SailingSA Marketplace Index (+https://sailingsa.co.za/marketplace/)"
BASE = "https://sailingsa.co.za/marketplace/"
PLACEHOLDER = "img/placeholder-noimage.jpg"
GUM = "https://www.gumtree.co.za/boats-watercraft"
BOB = "https://www.bobshop.co.za/jsp/tradesearch/TradeSearch.jsp?"
HOBIE = "https://hobiecape.co.za/second-hand"
SYC = "https://www.stilbaaiyachtclub.co.za/forsalebymember1"
JUNK = "https://www.junkmail.co.za/boats-and-watercraft/sail-boats"
FB = "https://www.facebook.com/marketplace/search/?query=sailing"
EMBEDDED = re.compile(r'(<script type="application/json" id="listings-data">).*?(</script>)', re.S)
SNAPSHOT_META = re.compile(r'(<p class="mp-meta">)Snapshot as of .*?</p>', re.S)
LIMIT = 120
PHOTO_LIMIT = 30
JUNKMAIL_BLOB_IMG = re.compile(
    r"https://junkmailimages\.blob\.core\.windows\.net/(?:thumb|large)/([a-f0-9]{32}\.jpe?g)",
    re.I,
)
PHOTO_HOSTS = {
    "Gumtree": {"media.gumtree.co.za", "www.gumtree.co.za"},
    "Bob Shop": {"img.bobshop.co.za"},
    "Hobie Cape": {"hobiecape.co.za", "qkxjnpksponeokgmwqip.supabase.co"},
    "Stilbaai Yacht Club": {"www.stilbaaiyachtclub.co.za", "stilbaaiyachtclub.co.za"},
    "Junk Mail": {"www.junkmail.co.za", "images.junkmail.co.za", "img.junkmail.co.za", "junkmailimages.blob.core.windows.net"},
    "Facebook Marketplace": {"scontent.xx.fbcdn.net", "external.xx.fbcdn.net"},
}


def fetch(url):
    time.sleep(.18)
    with urlopen(Request(url, headers={"User-Agent": UA}), timeout=12) as response:
        if urlsplit(response.url).hostname != urlsplit(url).hostname:
            raise ValueError("redirected outside source")
        data = response.read(3_000_001)
        if len(data) > 3_000_000:
            raise ValueError("source page too large")
        final = response.url
    return BeautifulSoup(data, "html.parser"), final


def links(soup, page, path_re):
    for a in soup.select("a[href]"):
        u = urlsplit(urljoin(page, a["href"]))
        if u.scheme == "https" and u.hostname == urlsplit(page).hostname and re.search(path_re, u.path):
            yield urlunsplit((u.scheme, u.netloc, u.path, "", ""))


def posted_moment(date):
    """Return the calendar day and, when the source has a clock time, that timestamp."""
    raw = str(date or "").strip()
    if not raw or raw.lower() in {"n/a", "none", "null"}:
        return None, None
    zone = ZoneInfo("Africa/Johannesburg")
    now = dt.datetime.now(zone)
    try:
        if re.fullmatch(r"\d{10,13}", raw):
            stamp = int(raw)
            if stamp > 10_000_000_000:
                stamp //= 1000
            moment = dt.datetime.fromtimestamp(stamp, zone)
        elif "T" in raw:
            moment = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=zone)
            moment = moment.astimezone(zone)
        else:
            day = dt.date.fromisoformat(raw[:10])
            if not dt.date(2000, 1, 1) <= day <= now.date():
                return None, None
            return day, None
    except (ValueError, OSError, OverflowError):
        return None, None
    if moment > now + dt.timedelta(days=1) or moment.year < 2000:
        return None, None
    return moment.date(), moment.isoformat(timespec="minutes")


def canonical_url(url):
    """Entire advert URL, ignoring only a www/mobile host prefix and tracking tags."""
    u = urlsplit(url or "")
    host = (u.hostname or "").lower()
    for prefix in ("www.", "m.", "web."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    path = re.sub(r"/+", "/", u.path or "").rstrip("/").lower()
    drop = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid", "mc_cid", "mc_eid"}
    query = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=False)
             if k.lower() not in drop and not k.lower().startswith("utm_")]
    return urlunsplit(("https", host, path, urlencode(query), (u.fragment or "").lower()))


def advert_slug(url):
    """The advert name inside the URL, with the source's listing id removed."""
    path = urlsplit(canonical_url(url)).path
    path = re.sub(r"-ls[a-z0-9]+$", "", path, flags=re.I)
    path = re.sub(r"/[a-f0-9]{32}$", "", path, flags=re.I)
    path = re.sub(r"/item/\d+$", "", path)
    path = re.sub(r"/p/\d+$", "", path)
    seg = re.sub(r"[^a-z0-9]+", "-", path.rstrip("/").split("/")[-1]).strip("-")
    if seg in {"marketplace", "second-hand", "item", "p", "boats-watercraft", "sail-boats", "search"}:
        return ""
    return seg


def key(source, url):
    u = urlsplit(url)
    path = u.path.rstrip("/")
    patterns = {"Gumtree": r"(-ls[a-z0-9]+)$", "Junk Mail": r"/([a-f0-9]{32})$",
                "Facebook Marketplace": r"/item/(\d+)$", "Bob Shop": r"/p/(\d+)$"}
    m = re.search(patterns.get(source, r"(?!)"), path, re.I)
    return (source, m[1].lower() if m else path.lower() + ("#" + u.fragment.lower() if u.fragment else ""))


def clean(s):
    return " ".join(html.unescape(str(s or "")).split())


def product_kind(title, boat=False):
    if re.search(r"built.to.order|wanted|buying/ selling|crew (?:wanted|offered)|\b(?:book|manual|magazine|model|display case|medal|pendant|stamps?|ornament|painting|drone|keyring|tug|trawler|bayliner|wellcraft|hatteras|propell?ors?|diesel engine|battery|cushions|cradle|tender|dog|pet|swimming|fishing|scuba)\b", title, re.I):
        return None
    if re.search(r"\b(?:life ?jacket|buoyancy aid|pfd|life vest)\b", title, re.I):
        return "pfd", "Lifejacket / PFD"
    if re.search(r"\b(?:sailing harness|trapeze harness)\b", title, re.I):
        return "harness", "Harness"
    if re.search(r"\b(?:mainsail|genoa|spinnaker|jib sail|catamaran sails)\b", title, re.I):
        return "sails", "Sails"
    if re.search(r"\b(?:winch|centreboard|furling|rudder|cam cleat|masts?)\b", title, re.I):
        return "hardware", "Hardware"
    if re.search(r"\b(?:wetsuit|drysuit|sailing gloves)\b", title, re.I):
        return "apparel", "Apparel"
    if re.search(r"\b(?:sailboat|sail boat|sailing dinghy|sailing boat|sailing yacht|hobie (?:cat )?\d+|catamaran|keelboat|optimist dinghy)\b", title, re.I):
        if not re.search(r"\b(?:cover|spares|mainsail|jib)\b", title, re.I):
            return "boat", "Boat"
    if boat and not re.search(r"\b(?:jet ski|outboard|speedboat|motorboat|rubber duck|kayak|fishing boat|canoe|twin diesel|diesel cruiser|motor cruiser|cabin cruiser|bowrider|powerboat|power boat|ski boat|seadoo)\b", title, re.I):
        return "boat", "Boat"
    return None


COMPETE_RE = re.compile(
    r"\b(?:ilca\s*[467]|ilca\s*4(?:\.7)?|lasers?|lazers?|optimists?|dart\s*18|"
    r"hobie(?:\s*cat)?\s*(?:14|16|18|tiger)|hobie\s*(?:cat\b|catamaran)|"
    r"\d+\s*f(?:oo|ee)?t\s*hob(?:ie|i|y)|hob(?:ie|i|y)\s*cat\b|"
    r"hunter\s*19|j\s*/?\s*22|dabchicks?|mirrors?|finns?|l\s*26|\b420\b|halcats?|sonnets?|"
    r"rs\s*tera|tera\s*(?:sport|pro)|e*nterprises?|wayfarers?|contenders?|argies?|"
    r"extras?|"
    r"stadts?|cape\s*31|29ers?|\b505\b|miuras?|muiras?|flying\s*(?:15|fifteens?)|"
    r"gp\s*14|holidays?|solings?|mosquitos?|toppers?|df\s*95|\biom\b|lavranos)\b",
    re.I)


def compete_boat(title):
    """A boat in a class this site's sailors actually race."""
    return bool(COMPETE_RE.search(title or ""))


def money(value):
    try:
        z = float(re.sub(r"[R,\s]", "", str(value or "")))
        return int(z) if z > 0 else None
    except (ValueError, OverflowError):
        return None


def source_description(raw):
    raw = str(raw or "").strip()
    for token in (chr(0), chr(13)):
        raw = raw.replace(token, "")
    if re.search(r"</?[a-z][^>]*>", raw, re.I):
        s = BeautifulSoup(raw, "html.parser")
        for node in s.select("script,style,iframe"):
            node.decompose()
        raw = s.get_text("\n", strip=True)
    return raw[:24000].strip()


def with_description(r, raw):
    body = source_description(raw)
    excerpt = clean(body)
    if len(excerpt)>190:
        excerpt = excerpt[:190].rsplit(" ",1)[0] + "…"
    return {**r, "description":body, "excerpt":excerpt, "import_schema":2}


def advert(source, url, title, price=None, location="", date=None, boat=False, photos=None, description=""):
    title = clean(title)
    title = re.sub(r"\s*[.;,–-]*\s*(?:call|whatsapp|contact)\s+(?=[^\d]{0,30}(?:\+27|0)[\d -]{8,}).*$","",title,flags=re.I).strip()
    typ = product_kind(title, boat)
    if not typ or not title or len(title) > 240 or urlsplit(url).scheme != "https":
        return None
    ident = hashlib.sha256(repr(key(source, url)).encode()).hexdigest()[:12]
    posted, posted_at = posted_moment(date)
    price = money(price)
    label = "POA" if price is None else "R " + f"{price:,}".replace(",", " ")
    location = clean(location)[:160]
    region, region_label = "other", "Other"
    for pattern, code, name in (
        (r"cape town|stellenbosch|paarl|simonstown", "ct", "Cape Town"),
        (r"hermanus|gansbaai|kleinmond", "overberg", "Overberg"),
        (r"western cape|langebaan|stilbaai", "wc", "Rest of Western Cape"),
        (r"johannesburg|pretoria|gauteng|randburg|midrand", "gauteng", "Gauteng"),
        (r"durban|richards bay|kwazulu", "kzn", "KwaZulu-Natal"),
        (r"gqeberha|port elizabeth|eastern cape", "ec", "Eastern Cape"),
    ):
        if re.search(pattern, location, re.I):
            region, region_label = code, name
            break
    record = dict(id=ident, title=title, price_raw=label, price_label=label, price_zar=price,
                location=location, region=region, region_label=region_label,
                date_raw=str(date or ""), posted_on=posted.isoformat() if posted else None,
                posted_at=posted_at,
                date_approx=False, posted_label=posted.strftime("%d %B %Y") if posted else "date unknown",
                online_label="See original advert", sort_date=posted.toordinal() if posted else 0,
                kind="boat" if typ[0]=="boat" else "gear", subtype=typ[0], subtype_label=typ[1],
                source=source, url=url,
                tags=(["Class boat"] if typ[0]=="boat" and compete_boat(title) else []),
                compete=typ[0]=="boat" and compete_boat(title),
                detail="", hidden_default=False, image=PLACEHOLDER,
                has_image=False, image_status="see original advert", description="", excerpt="",
                gallery=[], image_count=0, href=f"l/{ident}/", gone=False, blocked=False, block_reason="",
                _photos=photos)
    return with_description(record,description)


def structured(soup):
    for node in soup.select('script[type="application/ld+json"]'):
        try:
            d = json.loads(node.string or "")
            yield from d if isinstance(d, list) else d.get("@graph", [d])
        except (ValueError, AttributeError):
            continue


def photo_candidates(source, page, raw):
    if isinstance(raw, str) or isinstance(raw, dict):
        raw = [raw]
    found = []
    for item in raw or []:
        if isinstance(item, dict):
            item = item.get("image") or item.get("contentUrl") or item.get("url")
        if not isinstance(item, str) or not item:
            continue
        u = urlsplit(urljoin(page, item))
        host = u.hostname or ""
        facebook_photo = source == "Facebook Marketplace" and (host.endswith(".fbcdn.net") or host.startswith("scontent"))
        deny = ("google.com", "google.co.za", "gstatic.com", "doubleclick.net", "facebook.com", "fbcdn.net", "gravatar.com", "schema.org", "googletagmanager.com", "ytimg.com")
        web_photo = source == "Web" and not any(host == b or host.endswith("." + b) for b in deny)
        if (u.scheme == "https" and (host in PHOTO_HOSTS.get(source,set()) or facebook_photo or web_photo)
                and not u.username and not u.password and u.port in (None,443)
                and not re.search(r"placeholder|og-default|opengraph-image|noimage|/logos?/",u.path,re.I)):
            url = u._replace(fragment="").geturl()
            if url not in found:
                found.append(url)
    return found[:PHOTO_LIMIT]


class NoPhotoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_photo(url):
    req = Request(url,headers={"User-Agent":UA,"Accept":"image/jpeg,image/png,image/webp"})
    with build_opener(NoPhotoRedirect()).open(req,timeout=8) as r:
        if not r.headers.get_content_type().startswith("image/"):
            raise ValueError("not an image response")
        payload = r.read(6_000_001)
    if len(payload)>6_000_000:
        raise ValueError("image too large")
    with Image.open(BytesIO(payload)) as im:
        if im.format not in {"JPEG","PNG","WEBP"} or min(im.size)<180 or im.width*im.height>25_000_000:
            raise ValueError("unsupported image or dimensions")
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1400,1400))
        full = BytesIO()
        im.save(full,"JPEG",quality=85,optimize=True)
        im.thumbnail((600,480))
        thumb = BytesIO()
        im.save(thumb,"JPEG",quality=83,optimize=True)
    return full.getvalue(), thumb.getvalue()


def collect_photos(r):
    raw = r.get("_photos")
    if raw is None:
        # For already-published Gumtree adverts from the first import.
        if r["source"] != "Gumtree" or urlsplit(r["url"]).hostname != "www.gumtree.co.za":
            return []
        soup,_ = fetch(r["url"])
        p = next((x for x in structured(soup) if x.get("@type")=="Product"),{})
        raw = p.get("image")
    result, seen = [], set()
    for url in photo_candidates(r["source"],r["url"],raw):
        parsed = urlsplit(url)
        variants = [url]
        if parsed.hostname=="media.gumtree.co.za" and parsed.path.startswith("/v1/images/za_listing_"):
            # Same large-photo variant used by the public listing gallery.
            query = {**dict(parse_qsl(parsed.query)),"size":"l"}
            variants.insert(0,parsed._replace(query=urlencode(query)).geturl())
        if parsed.hostname == "junkmailimages.blob.core.windows.net" and parsed.path.startswith("/thumb/"):
            variants.insert(0, parsed._replace(path="/large/" + parsed.path[len("/thumb/"):]).geturl())
        for variant in dict.fromkeys(variants):
            try:
                full, thumb = fetch_photo(variant)
                break
            except (OSError, ValueError, Image.DecompressionBombError):
                continue
        else:
            continue
        digest = hashlib.sha256(full).digest()
        if digest not in seen:
            seen.add(digest)
            result.append((full,thumb))
    return result


def with_photos(r, images, root, publish):
    ident = r["id"]
    if not re.fullmatch(r"[a-f0-9]{12}",ident):
        raise ValueError("invalid advert id")
    gallery = [f"img/{ident}/{n:02}.jpg" for n in range(1,len(images)+1)]
    thumb = f"img/{ident}/thumb.jpg"
    if publish:
        (root/"img"/ident).mkdir(exist_ok=True)
        for path,(full,_) in zip(gallery,images):
            atomic(root/path,full)
        atomic(root/thumb,images[0][1])
    result = {k:v for k,v in r.items() if k!="_photos"}
    result.update(image=thumb, gallery=gallery, image_count=len(gallery),
                  has_image=True,image_status="cached source photos")
    return result


def gumtree(known):
    candidates = {}
    for path, boat in (("/yachts-sailboats", True), ("?q=sailing", False), ("?q=sails", False)):
        root = GUM + path
        for page in range(1, 8 if boat else 4):
            url = root if page == 1 else root + ("&" if "?" in root else "?") + f"page={page}"
            s, _ = fetch(url)
            found = list(links(s, root, r"/[^/]+-ls[a-z0-9]{14,}$"))
            if not found:
                if page == 1 and boat:
                    raise ValueError("Gumtree listings markup missing")
                break
            for u in found:
                candidates.setdefault(u, boat)
            if not s.select_one(f'a[href$="page={page+1}"]'):
                break
    for u, boat in list((u,b) for u,b in candidates.items() if key("Gumtree",u) not in known)[:LIMIT]:
        try:
            s,_ = fetch(u)
        except (OSError, ValueError) as exc:
            print("Gumtree detail error", str(exc)[:130], flush=True)
            continue
        p = next((n for n in structured(s) if n.get("@type") == "Product"), {})
        offer = p.get("offers") or {}
        if isinstance(offer, dict) and str(offer.get("availability","")).endswith("InStock"):
            desc = clean(p.get("description"))
            sailing = re.search(r"\b(?:sail\w*|yacht|rigging|keel|mast|catamaran)\b",desc,re.I)
            yield advert("Gumtree", u, p.get("name"), offer.get("price"), offer.get("areaServed"), offer.get("validFrom"), bool(boat and sailing), photos=p.get("image") or [],description=p.get("description"))


def bobshop(_):
    found_any = False
    for term in ("buoyancy aid", "sailing life jacket", "sailing harness", "sailboat winch", "dinghy sail", "sailing wetsuit"):
        for page in range(1, 4):
            soup,_ = fetch(BOB + urlencode(dict(IncludedKeywords=term,pageNo=page)))
            data = None
            for script in soup.select("script"):
                raw = script.string or ""
                if raw.lstrip().startswith('{"totalResults"'):
                    data = json.loads(raw)
                    break
            if not data:
                if page == 1:
                    print("Bob Shop: missing product data for",term,flush=True)
                break
            found_any = True
            for item in data.get("trade", []):
                u = item.get("url","")
                if urlsplit(u).hostname != "www.bobshop.co.za" or item.get("status") != "OPEN":
                    continue
                title = clean(item.get("title"))
                kind = product_kind(title)
                if not kind or kind[0]=="boat":
                    continue
                if kind[0] not in ("pfd","harness") and not re.search(r"\b(?:sail\w*|dinghy|yacht|harken|ronstan|lewmar|zhik|gill|rooster)\b",title,re.I):
                    continue
                if re.search(r"\b(?:trailer|truck|atv|4x4|diving|dive|surfing|kayak|canoe)\b",title,re.I):
                    continue
                opened = item.get("openTime")
                if isinstance(opened, (float, int)):
                    try:
                        opened = dt.datetime.fromtimestamp(opened/(1000 if opened>1e11 else 1),dt.timezone.utc).isoformat()
                    except (ValueError, OverflowError, OSError):
                        opened = None
                yield advert("Bob Shop", u, title, item.get("amount"),date=opened,photos=item.get("images") or [],description=item.get("description") or item.get("shortDescription"))
            if page * data.get("resultsPerPage",24) >= data.get("totalResults",0):
                break
    if not found_any:
        raise ValueError("Bob Shop product data missing")


def hobie(_):
    s,_ = fetch(HOBIE)
    cards = [x for x in s.select("article") if x.select_one("h2,h3")]
    if not cards:
        raise ValueError("Hobie Cape stock markup missing")
    for card in cards:
        txt = clean(card.get_text(" ", strip=True))
        m = re.search(r"\bR\s*([\d ]+)",txt)
        heading = card.select_one("h2,h3")
        title = clean(heading.get_text(" ",strip=True))
        years = [clean(x.get_text(" ",strip=True)) for x in card.select("span,p,div") if re.fullmatch(r"(?:19|20)\d{2}",clean(x.get_text(" ",strip=True)))]
        if years and not re.search(r"\b(?:19|20)\d{2}\b",title):
            title += " " + years[0]
        if "Available" not in txt or not m or not title:
            continue
        price = money(m[1])
        img = card.select_one("img[src]")
        uid = re.search(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",img["src"],re.I) if img else None
        if uid:
            yield advert("Hobie Cape", HOBIE+"#stock-"+uid[0], title,price,"Langebaan",boat=True,
                         photos=[urljoin(HOBIE,i["src"]) for i in card.select("img[src]")],
                         description="\n".join(i.get_text(" ",strip=True) for i in card.select("p")))


def stilbaai(known):
    s,_ = fetch(SYC)
    for u in sorted(set(links(s,SYC,r"/forsalebymember1/[^/]+/?$"))):
        if key("Stilbaai Yacht Club",u) in known:
            continue
        s,_ = fetch(u)
        meta = lambda k: (s.find("meta",property=k) or {}).get("content","")
        title = meta("og:title")
        summary = clean(meta("og:description"))
        if re.search(r"\b(?:sold|withdrawn)\b",title,re.I):
            continue
        m = re.search(r"\bR\s*([\d, ]+)",summary)
        product = next((x for x in structured(s) if x.get("@type")=="Product"),{})
        yield advert("Stilbaai Yacht Club",u,title,m[1] if m else None,"Stilbaai",boat=True,
                     photos=product.get("image") or [],
                     description=product.get("description") or meta("og:description"))


class JunkBrowser:
    """Junk Mail sits behind a Cloudflare check that urllib cannot clear."""

    def __init__(self):
        node = "/opt/node-v22.23.4/bin/node"
        script = str(Path(__file__).with_name("junkmail_browser.js"))
        self.proc = subprocess.Popen([node, script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, start_new_session=True)

    def fetch(self, url, timeout=75):
        last = None
        for attempt in (1, 2):
            try:
                return self._once(url, timeout)
            except ValueError as exc:
                last = exc
                if attempt == 1 and "did not finish" in str(exc):
                    continue
                raise
        raise last

    def _once(self, url, timeout):
        self.proc.stdin.write(url + "\n")
        self.proc.stdin.flush()
        ready, _, _ = select.select([self.proc.stdout], [], [], timeout)
        if not ready:
            raise TimeoutError("Junk Mail browser timed out")
        line = self.proc.stdout.readline()
        if not line:
            err = self.proc.stderr.read()[-400:]
            raise RuntimeError("Junk Mail browser closed " + err)
        msg = json.loads(line)
        if msg.get("error"):
            raise ValueError(msg["error"])
        final = msg.get("final") or url
        if urlsplit(final).hostname != "www.junkmail.co.za":
            raise ValueError("redirected outside source")
        return BeautifulSoup(msg.get("html") or "", "html.parser"), final

    def close(self):
        if not self.proc or self.proc.poll() is not None:
            return
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGKILL)


def junkmail_posted(soup):
    """Junk Mail shows 'Posted: > 1 month ago' instead of an ISO date."""
    text = soup.get_text(" ", strip=True) if hasattr(soup, "get_text") else str(soup)
    zone = ZoneInfo("Africa/Johannesburg")
    now = dt.datetime.now(zone)
    if re.search(r"Posted:\s*today\b", text, re.I):
        return now.date().isoformat()
    if re.search(r"Posted:\s*yesterday\b", text, re.I):
        return (now.date() - dt.timedelta(days=1)).isoformat()
    m = re.search(
        r"Posted:\s*(?:>\s*)?(\d+)\s+(hour|hours|hr|hrs|day|days|month|months|year|years)\s+ago",
        text, re.I,
    )
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2).lower()
    if unit.startswith("hour") or unit.startswith("hr"):
        delta = dt.timedelta(hours=n)
    elif unit.startswith("day"):
        delta = dt.timedelta(days=n)
    elif unit.startswith("month"):
        delta = dt.timedelta(days=30 * n)
    else:
        delta = dt.timedelta(days=365 * n)
    return (now - delta).date().isoformat()


def junkmail_listing_fields(soup, url):
    """JSON-LD Product is often missing; fall back to the visible listing and Open Graph tags."""
    p = next((n for n in structured(soup) if n.get("@type") == "Product"), {})
    o = p.get("offers") if isinstance(p.get("offers"), dict) else {}
    title = clean(p.get("name") or "")
    if not title:
        h1 = soup.select_one("h1") if hasattr(soup, "select_one") else None
        title = clean(h1.get_text(" ", strip=True) if h1 else "")
    if not title:
        og = soup.find("meta", property="og:title") if hasattr(soup, "find") else None
        title = clean((og.get("content") if og else "") or "")
    title = re.sub(r"\s*\|\s*Junk Mail.*$", "", title, flags=re.I).strip()
    desc = p.get("description") or ""
    if not desc:
        ogd = None
        if hasattr(soup, "find"):
            ogd = soup.find("meta", property="og:description") or soup.find("meta", attrs={"name": "description"})
        desc = (ogd.get("content") if ogd else "") or ""
    if not desc and hasattr(soup, "find"):
        ip = soup.find(attrs={"itemprop": "description"})
        desc = (ip.get("content") if ip else "") or (ip.get_text(" ", strip=True) if ip else "")
    price = o.get("price")
    if price in (None, "", []):
        ip = soup.find(attrs={"itemprop": "price"}) if hasattr(soup, "find") else None
        price = (ip.get("content") if ip else None) or (ip.get_text(" ", strip=True) if ip else None)
    photos = photo_candidates("Junk Mail", url, p.get("image")) or junkmail_photo_urls(soup)
    posted = junkmail_posted(soup)
    return title, price, desc, photos, o, posted


def junkmail_photo_urls(soup):
    """JSON-LD Product.image is often empty; listing photos still sit on the blob CDN."""
    chunks = [soup if isinstance(soup, str) else str(soup)]
    if not isinstance(soup, str) and hasattr(soup, "select"):
        for img in soup.select("img"):
            for attr in ("src", "data-src", "data-lazy", "data-original"):
                val = img.get(attr)
                if val:
                    chunks.append(val)
        for meta in soup.select('meta[property="og:image"], meta[name="og:image"]'):
            val = meta.get("content")
            if val:
                chunks.append(val)
    found, seen = [], set()
    for name in JUNKMAIL_BLOB_IMG.findall("\n".join(chunks)):
        url = f"https://junkmailimages.blob.core.windows.net/large/{name}"
        if url not in seen:
            seen.add(url)
            found.append(url)
        if len(found) >= PHOTO_LIMIT:
            break
    return found


def junk_place(url, offer):
    loc = offer.get("areaServed") if isinstance(offer, dict) else None
    if isinstance(loc, dict):
        loc = loc.get("name") or loc.get("addressLocality") or ""
    if loc:
        return loc
    parts = [p for p in urlsplit(url).path.split("/") if p]
    if len(parts) >= 5 and parts[0] == "boats-and-watercraft" and parts[1] == "sail-boats":
        return parts[3].replace("-", " ") + ", " + parts[2].replace("-", " ")
    return ""


def junkmail(known):
    browser = JunkBrowser()
    try:
        u = JUNK
        visited_pages, seen_adverts = set(), set()
        for page in range(1, 9):
            visited_pages.add(u)
            s, _ = browser.fetch(u)
            found = sorted(set(links(s, u, r"^/boats-and-watercraft/sail-boats/(?:[^/]+/)+[a-f0-9]{32}/?$")))
            if not found:
                raise ValueError("Junk Mail listing markup missing")
            for v in found:
                identity = key("Junk Mail", v)
                if identity in known or identity in seen_adverts:
                    continue
                seen_adverts.add(identity)
                try:
                    d, _ = browser.fetch(v)
                except (ValueError, TimeoutError) as exc:
                    if "did not finish" not in str(exc) and "timed out" not in str(exc):
                        raise
                    browser.close()
                    browser = JunkBrowser()
                    try:
                        d, _ = browser.fetch(v)
                    except (ValueError, TimeoutError) as exc2:
                        print("junkmail skip", v, str(exc2)[:120], flush=True)
                        continue
                title, price, desc, photos, o, posted = junkmail_listing_fields(d, v)
                if not title:
                    print("junkmail skip markup", v, flush=True)
                    continue
                blob = f"{title}\n{desc or ''}"
                sail = bool(re.search(r"sail|hobie|catamaran|dingh|yacht|optimist|laser|\bdart\b|windsurf|keel|ketch|sloop|trapper|enterprise|mirror|soling|sonnet|flying fifteen", title, re.I))
                if re.search(r"\bgemini\b", title, re.I) and re.search(r"catamaran|\bsail|105|legacy", title, re.I):
                    sail = True
                motor = bool(re.search(r"bowrider|cabin cruiser|outboard|speedboat|jet ski|seadoo|ski boat|mercury|yamaha|t-?top|fish hatch|power ?boat|\brib\b", blob, re.I))
                if motor and not re.search(r"sail|hobie|catamaran|dingh|yacht", title, re.I):
                    sail = False
                yield advert("Junk Mail", v, title, price, junk_place(v, o), date=posted, boat=sail,
                             photos=photos, description=desc)
            next_path = urlsplit(JUNK).path + f"/page{page+1}"
            nxt = next(links(s, u, r"^" + re.escape(next_path) + r"/?$"), None)
            if not nxt or nxt in visited_pages:
                break
            u = nxt
    finally:
        browser.close()


FB_COOKIE = Path("/var/lib/sailingsa/marketplace-refresh/facebook-cookies")
FB_BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
FB_TERMS = ("sailing", "hobie", "laser", "catamaran", "dinghy", "yacht", "optimist", "mirror", "soling", "flying fifteen")
FB_POWER = re.compile(r"jet ski|outboard|speedboat|bowrider|cabin cruiser|ski boat|seadoo|motor cruiser|twin diesel|powerboat|motor yacht|motor catamaran|flybridge|\byanmar\b|\bmercury\b|\byamaha\b|\bsuzuki\b|\btohatsu\b|\bford\b|printer|toner|engrav|cutter|laser level|laser disc|spark|hatchback|iridium|\blaser cut\b", re.I)
FB_SAIL = re.compile(r"\bhobies?\b|\bilca\b|\blazer\b.{0,24}\bsailing\b|\bsailing\b.{0,24}\blazer\b|\blaser\b.{0,24}\b(?:sail|dinghy|radial|pico|bahia|stratos|4\.7)\b|\b(?:sail|dinghy|radial).{0,24}\blaser\b|\bdart\s*\d|\bnacra\b|\btornado\b|sailing boats?|sailboats?|sailing yachts?|sailing dingh|\bsloops?\b|\bketches?\b|\boptimists?\b|\bsolings?\b|flying fifteens?|\bmirrors?\b.{0,20}\b(?:dinghy|sail)|\bdingh(?:y|ies)\b.{0,20}\bmirrors?\b|\bcatamarans?\b", re.I)
FB_SKIP = re.compile(r"shade sail|waterproof tarp|airpods?|\bspear\b|figurine|pessimist|\bbolling\b|\bmain ?sails?\b", re.I)


def fb_unescape(value):
    try:
        return json.loads('"' + value + '"')
    except ValueError:
        return value


def fb_open(url):
    raw = FB_COOKIE.read_text(encoding="utf-8").strip()
    if "c_user=" not in raw or "xs=" not in raw:
        raise PermissionError("Facebook Marketplace requires an approved signed-in source")
    req = Request(url, headers={
        "User-Agent": FB_BROWSER,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cookie": raw,
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Upgrade-Insecure-Requests": "1",
    })
    with urlopen(req, timeout=40) as response:
        final = response.url
        data = response.read(4_000_001)
    if "/login" in urlsplit(final).path:
        raise PermissionError("Facebook Marketplace requires an approved signed-in source")
    if len(data) > 4_000_000:
        raise ValueError("Facebook Marketplace page too large")
    return data.decode("utf-8", "replace")


def fb_cards(text):
    needle = '"listing":{"__typename":"GroupCommerceProductItem","id":"'
    idx = 0
    while True:
        i = text.find(needle, idx)
        if i < 0:
            return
        window = text[i:i + 3500]
        ident = re.match(r'"listing":\{"__typename":"GroupCommerceProductItem","id":"(\d+)"', window)
        title = re.search(r'"marketplace_listing_title":"((?:\\.|[^"\\])*)"', window)
        if not (ident and title):
            idx = i + len(needle)
            continue
        price = re.search(r'"amount":"([0-9]+(?:\.[0-9]+)?)"', window)
        city = re.search(r'"display_name":"((?:\\.|[^"\\])*)"', window)
        created = re.search(r'"creation_time":(\d+)', window)
        photo = re.search(r'"uri":"((?:\\.|[^"\\])*)"', window)
        yield {
            "id": ident.group(1),
            "title": clean(fb_unescape(title.group(1))),
            "price": price.group(1) if price else None,
            "location": clean(fb_unescape(city.group(1))) if city else "",
            "created": int(created.group(1)) if created else None,
            "photo": fb_unescape(photo.group(1)) if photo else "",
        }
        idx = i + len(needle)


def fb_details(text):
    """Full seller text and every item photo, from the Marketplace item page."""
    described = re.search(r'"redacted_description":\{"text":"((?:\\.|[^"\\])*)"', text)
    description = clean(fb_unescape(described.group(1))) if described else ""
    photos, seen = [], set()
    start = text.find('"listing_photos":')
    if start < 0:
        return description, photos
    end = text.find('"pre_recorded_videos"', start)
    chunk = text[start:end if end > start else start + 80000]
    for raw in re.findall(r'"uri":"((?:\\.|[^"\\])*)"', chunk):
        url = fb_unescape(raw)
        host = urlsplit(url).hostname or ""
        if not (url.startswith("https://") and (host.endswith(".fbcdn.net") or host.startswith("scontent"))):
            continue
        ident = re.search(r"/([^/?]+_n)\.", urlsplit(url).path)
        token = ident.group(1) if ident else url.split("?", 1)[0]
        if token in seen:
            continue
        seen.add(token)
        photos.append(url)
        if len(photos) >= PHOTO_LIMIT:
            break
    return description, photos


def facebook(known):
    if not FB_COOKIE.is_file():
        raise PermissionError("Facebook Marketplace requires an approved signed-in source")
    produced, seen, any_cards = 0, set(), False
    for term in FB_TERMS:
        if produced >= 40:
            break
        try:
            text = fb_open(FB.split("?", 1)[0] + "?" + urlencode({"query": term}))
        except (OSError, ValueError):
            continue
        cards = list(fb_cards(text))
        if cards:
            any_cards = True
        for card in cards:
            if produced >= 40:
                break
            title = card["title"]
            if not title or FB_SKIP.search(title):
                continue
            sail = FB_SAIL.search(title)
            if FB_POWER.search(title):
                if not (sail and re.search(r"outboard", title, re.I) and re.search(r"dinghy|hobie|laser|lazer|optimist|mirror", title, re.I)):
                    continue
            if not sail and not product_kind(title, False):
                continue
            url = f"https://www.facebook.com/marketplace/item/{card['id']}/"
            identity = key("Facebook Marketplace", url)
            if identity in known or identity in seen:
                continue
            seen.add(identity)
            try:
                item = fb_open(url)
            except (OSError, ValueError):
                continue
            description, photos = fb_details(item)
            if not description:
                continue
            if not photos and str(card["photo"]).startswith("https://"):
                photos = [card["photo"]]
            posted = str(card["created"]) if card["created"] else None
            price = card["price"]
            try:
                if price is not None and float(price) <= 1:
                    price = None
            except ValueError:
                price = None
            row = advert("Facebook Marketplace", url, title, price, card["location"], posted,
                         boat=bool(sail), photos=photos, description=description)
            if row:
                row["import_schema"] = 3
            if not row:
                continue
            produced += 1
            yield row
    if not any_cards:
        raise ValueError("Facebook Marketplace returned no usable public listing feed")


GOOGLE_CLASSES = (
    "Ilca 6", "Ilca 7", "ILCA 4", "Optimist A", "Optimist B", "Dart 18", "Hobie 16", "Hobie 14",
    "Hunter 19", "J22", "Dabchick", "Mirror", "Finn", "L26", "420", "Halcat", "Sonnet",
    "RS Tera", "Hobie Tiger", "Stadt 23", "Extra", "Cape 31", "29er", "505", "Miura",
    "Flying 15", "GP14", "Holiday 23", "Soling", "Mosquito", "Topper",
)
GOOGLE_ALIASES = {
    "Ilca 6": ("ilca 6", "laser radial", "laser 6"),
    "Ilca 7": ("ilca 7", "laser standard", "laser 7", "ilca 7"),
    "ILCA 4": ("ilca 4", "laser 4.7", "laser 4"),
    "RS Tera": ("rs tera", "tera sport", "tera pro"),
}
GOOGLE_SKIP_HOSTS = {
    "sailingsa.co.za", "www.sailingsa.co.za", "www.facebook.com", "facebook.com", "m.facebook.com",
    "www.gumtree.co.za", "www.junkmail.co.za", "www.bobshop.co.za", "hobiecape.co.za", "www.hobiecape.co.za",
    "www.youtube.com", "youtube.com",
    "en.wikipedia.org", "www.wikipedia.org", "www.instagram.com",
    "www.carfind.co.za", "carfind.co.za", "www.autotrader.co.za", "autotrader.co.za",
    "www.cars.co.za", "cars.co.za",
}
GOOGLE_PLACES = ("Cape Town", "False Bay", "Langebaan", "Saldanha", "Hermanus", "Knysna", "Stilbaai",
                 "Durban", "Richards Bay", "Johannesburg", "Pretoria", "Gqeberha", "Port Elizabeth",
                 "East London", "Plettenberg Bay", "Mossel Bay", "George", "Stellenbosch")


def google_query(name):
    words = GOOGLE_ALIASES.get(name) or (name.lower(),)
    quoted = " OR ".join(f'"{w}"' for w in words)
    return f"{quoted} for sale South Africa"


def google_stale(url, text):
    if re.search(r"/20(?:1\d|2[0-3])(?:/|$)", url):
        return True
    head = text[:900]
    if re.search(r"\b(?:[2-9]|1\d)\s+years?\s+ago\b", head, re.I):
        return True
    if re.search(r"\b(?:sold|withdrawn|expired|no longer available|ad has ended)\b", head, re.I):
        return True
    return False


def google(known):
    """Search each fleet class on Google, open recent sale pages, and keep real boats."""
    node = "/opt/node-v22.23.4/bin/node"
    script = str(Path(__file__).with_name("google_browser.js"))
    cursor_path = Path("/var/lib/sailingsa/marketplace-refresh/google-cursor")
    only = os.environ.get("GOOGLE_CLASS", "").strip()
    if only:
        chosen = [only]
    else:
        try:
            cursor = int(cursor_path.read_text().strip() or "0")
        except (OSError, ValueError):
            cursor = 0
        width = 6
        chosen = [GOOGLE_CLASSES[(cursor + i) % len(GOOGLE_CLASSES)] for i in range(width)]
    proc = subprocess.Popen([node, script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, start_new_session=True)
    found = False
    blocked = False
    seen = set()
    try:
        for name in chosen:
            proc.stdin.write(google_query(name) + "\n")
        proc.stdin.close()
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if item.get("error") and not item.get("url"):
                raise ValueError(item["error"][:180])
            if item.get("done"):
                ready = ((item.get("ready") or {}).get("text") or "").lower()
                if "unusual traffic" in ready or "not a robot" in ready:
                    blocked = True
                continue
            url = item.get("url") or ""
            title = clean(item.get("title") or "")
            text = clean(item.get("text") or "")
            host = (urlsplit(url).hostname or "").lower()
            if not url.startswith("https://") or host in GOOGLE_SKIP_HOSTS or host.endswith(".google.com"):
                continue
            if re.search(r"/boats/(?:condition|country|type)|boats for sale|sailboats for sale|/product-tag/|/product-category/", url + " " + title, re.I):
                continue
            if google_stale(url, f"{title}\n{text}"):
                continue
            blob = f"{title}\n{text[:800]}".lower()
            if not re.search(r"for sale|selling|\bpriced\b|r\s?\d", blob, re.I):
                continue
            if not any(alias in blob for name in chosen for alias in (GOOGLE_ALIASES.get(name) or (name.lower(),))):
                continue
            sa_place = any(p.lower() in blob for p in GOOGLE_PLACES)
            foreign = re.search(r"\b(?:UK|United Kingdom|Australia|New Zealand|USA|Europe)\b", title)
            if foreign and not sa_place:
                continue
            if not (sa_place or (host.endswith(".co.za") and not foreign) or "south africa" in blob):
                continue
            if key("Web", url) in known or url in seen:
                continue
            seen.add(url)
            found = True
            place = next((p for p in GOOGLE_PLACES if p.lower() in blob), "South Africa" if "south africa" in blob or host.endswith(".co.za") else "")
            raw_photos = item.get("images") or ([item.get("image")] if item.get("image") else [])
            photos = [u for u in raw_photos if str(u).startswith("https://")][:8]
            priced = re.search(r"\bR\s?([0-9][0-9 ]{2,})", text)
            row = advert("Web", url, title, priced.group(1) if priced else None, place, boat=True,
                         photos=photos, description=text[:4000] or title)
            if row:
                yield row
        err = proc.stderr.read()[-300:]
        code = proc.wait(timeout=20)
        if blocked and not found:
            raise ValueError("Google asked to confirm this network")
        if code and not found:
            raise ValueError("Google search did not finish " + err)
        if not only and not code and not blocked:
            try:
                cursor_path.write_text(str((cursor + width) % len(GOOGLE_CLASSES)))
            except (OSError, NameError):
                pass
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
    if not found and not only:
        return


SOURCES = {"Gumtree":gumtree,"Junk Mail":junkmail,"Bob Shop":bobshop,"Hobie Cape":hobie,
           "Stilbaai Yacht Club":stilbaai,"Facebook Marketplace":facebook,"Web":google}
PAUSED_SOURCES = set()


def stamp_snapshot(html, rows, when):
    """Keep the public snapshot line on the last refresh, not the original 17 Nov scrape."""
    when = when.astimezone(ZoneInfo("Africa/Johannesburg"))
    day = f"{when.day} {when.strftime('%B %Y')}"
    built = when.isoformat(timespec="seconds")
    n = len(rows)
    text = (
        f"Snapshot as of {day} (Africa/Johannesburg). "
        f"{n} listings collected; probable duplicates are hidden unless you choose to show them. "
        f"Built {built}."
    )
    if not SNAPSHOT_META.search(html):
        raise ValueError("marketplace snapshot meta missing")
    return SNAPSHOT_META.sub(lambda m: m.group(1) + text + "</p>", html, count=1)


def unwanted(r):
    """Real sailing boats only. A dinghy that merely mentions an outboard stays."""
    title = r.get("title") or ""
    url = r.get("url") or ""
    blob = title + "\n" + (r.get("description") or "") + "\n" + url
    if re.search(r"carfind|autotrader\.co\.za|cars\.co\.za|/cars-for-sale/|\bcars for sale\b", blob, re.I):
        return True
    if re.search(r"\bbmw\s*\d|\btoyota\s+(hilux|corolla|fortuner)|\bvolkswagen\s+polo\b", title, re.I):
        return True
    if re.search(r"scale model|model boat|model ship|model yacht|toy boat|miniature|radio.?controlled|\brc boat\b|figurine|ornament", blob, re.I):
        return True
    if r.get("kind") == "boat":
        price = r.get("price_zar")
        has_size = re.search(r"\b\d+(?:[.,]\d+)?\s*(?:ft|foot|feet|m|metre|meter)\b", blob, re.I)
        has_class = re.search(r"hobie|optimist|mirror|\blaser\b|\blazer\b|\bilca\b|soling|dabchick|topper|sunbird|wayfarer|prout|\bdart\b|nacra|sprog|halcat|mosquito|extra|stadt", title, re.I)
        if price is not None and price <= 2000 and not has_size and not has_class and re.search(r"sailing boats?|sailboats?", title, re.I):
            return True
        if re.search(r"t-?top|fish hatch|natal power|\bpower ?boats?\b|\brib\b|bowrider|speedboat|jet ski|seadoo|ski boat|cabin cruiser|motor cruiser|twin diesel", blob, re.I):
            return True
    return False


def variant_only(a, b):
    """Navy versus black, or XL versus XXL, is a different advert."""
    sizes = re.compile(r"^(?:xxs|xs|s|m|l|xl|xxl|xxxl|navy|black|red|blue|white|green|yellow|orange|grey|gray|small|medium|large)$")
    left = set(re.findall(r"[a-z0-9]+", clean(a.get("title")).lower()))
    right = set(re.findall(r"[a-z0-9]+", clean(b.get("title")).lower()))
    diff = left ^ right
    return bool(diff) and all(sizes.fullmatch(word) for word in diff)


def is_duplicate(r, old):
    if not r.get("price_zar") or r.get("price_zar") != old.get("price_zar") or variant_only(r, old):
        return False
    new_title, old_title = comparable_title(r), comparable_title(old)
    if len(new_title) >= 8 and len(old_title) >= 8 and SequenceMatcher(None, new_title, old_title).ratio() >= 0.96:
        return True
    new_body = clean(r.get("description"))[:320].lower()
    old_body = clean(old.get("description"))[:320].lower()
    return len(new_body) > 160 and len(old_body) > 160 and SequenceMatcher(None, new_body, old_body).ratio() >= 0.94


def slug_key(slug):
    parts = []
    for part in (slug or "").split("-"):
        parts.append(part[:-1] if len(part) > 3 and part.endswith("s") else part)
    return "-".join(parts)


def same_listing(a, b):
    """Same advert when the entire URL matches, or the advert name in the URL does."""
    if not a or not b or a.get("id") == b.get("id"):
        return False
    left, right = canonical_url(a.get("url")), canonical_url(b.get("url"))
    if left and left == right:
        return True
    slug_a, slug_b = slug_key(advert_slug(a.get("url"))), slug_key(advert_slug(b.get("url")))
    if slug_a and slug_a == slug_b and len(slug_a) >= 18 and a.get("price_zar") == b.get("price_zar"):
        return True
    words_a, words_b = clean(a.get("title")).split(), clean(b.get("title")).split()
    return len(words_a) >= 4 and len(words_b) >= 4 and is_duplicate(a, b)


def listing_rank(r):
    return (
        1 if r.get("posted_at") or r.get("posted_on") else 0,
        int(r.get("image_count") or 0),
        len(r.get("description") or ""),
    )


def dedupe_rows(rows):
    """Keep one copy of each advert. Prefer the copy that has a posted date and more photos."""
    kept = []
    dropped = []
    for r in sorted(rows, key=listing_rank, reverse=True):
        if any(same_listing(r, old) for old in kept):
            dropped.append(r)
        else:
            kept.append(r)
    keep_ids = {r["id"] for r in kept}
    return [r for r in rows if r["id"] in keep_ids], dropped


def fingerprint(r):
    title = clean(r["title"]).lower()
    if r["source"] == "Hobie Cape":
        title = re.sub(r"\s*- pre-loved.*","",title)
        title = " ".join(sorted(re.findall(r"[a-z0-9]+",title)))
    else:
        title = " ".join(re.findall(r"[a-z0-9]+",title))
    return r["source"],title,r.get("price_zar")


def comparable_title(r):
    s = clean(r["title"]).lower()
    s = re.sub(r"\b(?:call|contact|whatsapp)\b.*","",s)
    s = re.sub(r"\br\s*\d[\d,. ]*(?:k|mil)?\b|\b(?:urgent|sale|price|reduced|reduction|drop|negotiable|cheap|bargain|deal|good|for|yacht|ft|feet)\b","",s)
    return " ".join(sorted(set(re.findall(r"[a-z0-9]+",s))))


def atomic(path, data):
    fd,tmp = tempfile.mkstemp(dir=path.parent,prefix=".marketplace-")
    try:
        kwargs = {} if isinstance(data,bytes) else {"encoding":"utf-8"}
        with os.fdopen(fd,"wb" if isinstance(data,bytes) else "w",**kwargs) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def age_label(iso, has_time):
    zone = ZoneInfo("Africa/Johannesburg")
    try:
        then = dt.datetime.fromisoformat(iso) if has_time else dt.datetime.fromisoformat(iso + "T00:00:00+02:00")
        if then.tzinfo is None:
            then = then.replace(tzinfo=zone)
    except ValueError:
        return ""
    ms = (dt.datetime.now(zone) - then).total_seconds()
    if ms < 0:
        return "Today"
    if has_time and ms < 60:
        return "Just posted"
    if has_time and ms < 3600:
        mins = int(ms // 60)
        return f"{mins} min" if mins == 1 else f"{mins} mins"
    if has_time and ms < 86400:
        hrs = int(ms // 3600)
        return f"{hrs} hr" if hrs == 1 else f"{hrs} hrs"
    days = int(ms // 86400)
    if days < 1:
        return "Today"
    if days < 30:
        return f"{days} day" if days == 1 else f"{days} days"
    months = days // 30
    if months < 24:
        return f"{months} month" if months == 1 else f"{months} months"
    years = days // 365
    return f"{years} year" if years == 1 else f"{years} years"


def when_html(r):
    iso = str(r.get("posted_at") or r.get("posted_on") or "")
    label = r.get("posted_label") or "date unknown"
    if not iso or label == "date unknown":
        return '<p class="mp-when">Date not listed</p>'
    has_time = "T" in iso
    age = html.escape(age_label(iso, has_time))
    return (
        f'<p class="mp-when">Posted {html.escape(label)} · '
        f'<time class="mp-age" datetime="{html.escape(iso)}" data-time="{"1" if has_time else "0"}">{age}</time></p>'
    )


AGE_JS = """<script>
function mpAge(iso, hasTime) {
  if (!iso) return "";
  var then = new Date(hasTime ? iso : iso + "T00:00:00+02:00");
  if (isNaN(then.getTime())) return "";
  var ms = Date.now() - then.getTime();
  if (ms < 0) return "Today";
  var mins = Math.floor(ms / 60000), hrs = Math.floor(ms / 3600000);
  if (hasTime && mins < 1) return "Just posted";
  if (hasTime && mins < 60) return mins + (mins === 1 ? " min" : " mins");
  if (hasTime && hrs < 24) return hrs + (hrs === 1 ? " hr" : " hrs");
  var days = Math.floor(ms / 86400000);
  if (days < 1) return "Today";
  if (days < 30) return days + (days === 1 ? " day" : " days");
  var months = Math.floor(days / 30);
  if (months < 24) return months + (months === 1 ? " month" : " months");
  var years = Math.floor(days / 365);
  return years + (years === 1 ? " year" : " years");
}
function mpTick() {
  document.querySelectorAll("time.mp-age").forEach(function (el) {
    el.textContent = mpAge(el.getAttribute("datetime"), el.getAttribute("data-time") === "1");
  });
}
mpTick();
setInterval(mpTick, 60000);
</script>"""


def render_detail(r, template):
    e = html.escape
    title = e(r["title"])
    summary = e(r["excerpt"] or f'{r["title"]} · {r["price_label"]} · {r["source"]}')
    head = re.sub(r"<title>.*?</title>",lambda _:f"<title>{title} | Marketplace | SailingSA</title>",template,flags=re.S)
    head = re.sub(r'<meta name="description"[^>]*>',lambda _:f'<meta name="description" content="{summary}">',head)
    head = re.sub(r'<link rel="canonical"[^>]*>',lambda _:f'<link rel="canonical" href="{BASE}{r["href"]}">',head)
    gallery = ["/marketplace/"+p for p in r["gallery"]]
    first = e(gallery[0])
    thumbs = "".join(
        f'<button type="button" data-src="{e(p)}" aria-current="{str(i==0).lower()}" aria-label="Photo {i+1}"><img src="{e(p)}" alt="" loading="lazy"></button>'
        for i,p in enumerate(gallery)) if len(gallery)>1 else ""
    return head + f"""<main class="mp-wrap">
    <p class="mp-back"><a href="/marketplace/">← All classifieds</a></p>
    <article class="mp-advert">
    <div class="mp-gallery">
    <a class="mp-main" id="mainLink" href="{first}" target="_blank" rel="noopener noreferrer"><img id="mainImg" src="{first}" alt="{title}"></a>
    <div id="thumbs" class="mp-thumbs">{thumbs}</div>
    </div><div class="mp-info">
    <h1>{title}</h1><p class="mp-price">{e(r['price_label'])}</p>
    <p class="mp-loc">{e(" · ".join(x for x in (r['location'],r['region_label'],r['subtype_label']) if x))}</p>
    {when_html(r)}
    <section class="mp-desc"><h2>Original advert description</h2><p class="body">{e(r['description'])}</p></section>
    <p class="mp-source"><a href="{e(r['url'])}" rel="nofollow noopener noreferrer">View original advert on {e(r['source'])}</a>. Photos belong to the original seller or source.</p>
    </div></article><footer class="mp-foot"><p><a href="/marketplace/">Back to classifieds</a> · <a href="/">SailingSA home</a></p></footer></main>""" + """
    <script>document.getElementById("thumbs").addEventListener("click", function(e) {
      const b = e.target.closest("button[data-src]");
      if (!b) return;
      document.getElementById("mainImg").src = b.dataset.src;
      document.getElementById("mainLink").href = b.dataset.src;
      this.querySelectorAll("button").forEach(x => x.setAttribute("aria-current", x === b));
    });</script>""" + AGE_JS + """</body></html>\n"""


def run(root, state, publish, photos_only=False, facebook_media=False, web_only=False, dedupe_only=False, only=()):
    path = root / "listings.json"
    index = root / "index.html"
    rows = json.loads(path.read_text())
    rows, dropped = dedupe_rows(rows)
    junk = [r for r in rows if unwanted(r)]
    if junk:
        junk_ids = {r["id"] for r in junk}
        rows = [r for r in rows if r["id"] not in junk_ids]
        dropped = list(dropped) + junk
    source_html = index.read_text()
    match = EMBEDDED.search(source_html)
    if not (rows and isinstance(rows,list) and match and (root/PLACEHOLDER).is_file()):
        raise ValueError("unexpected existing Marketplace layout")
    known = {key(r["source"],r["url"]) for r in rows}
    fingerprints = {fingerprint(r) for r in rows if not r.get("gone")}
    ids = {r["id"] for r in rows}
    similar = {}
    baseline = json.loads((root/"build-report.json").read_text()).get("as_of","") if (root/"build-report.json").exists() else ""
    def bucket(r):
        return r["kind"],r.get("price_zar"),clean(r.get("location")).lower()
    priced = []
    for r in rows:
        if r.get("kind") and r.get("price_zar") and r.get("location") and not r.get("gone"):
            similar.setdefault(bucket(r),[]).append(comparable_title(r))
        if r.get("price_zar") and not r.get("gone"):
            priced.append(r)
    new, report = [], {}
    restored, held_existing = {}, []
    repair = [] if dedupe_only or (only and "Gumtree" not in only) else [r for r in rows if r.get("image_status") in ("see original advert","cached source photos")
              and r.get("import_schema",0)<2 and r.get("source")=="Gumtree"]
    def hydrate(r):
        source = r["source"]
        if urlsplit(r["url"]).hostname not in {"www.gumtree.co.za","www.bobshop.co.za"}:
            return r
        soup,_ = fetch(r["url"])
        product = next((x for x in structured(soup) if x.get("@type")=="Product"),{})
        desc = product.get("description")
        if not desc:
            block = soup.select_one(".description-html,[itemprop=description]")
            if block:
                desc = block.get_text("\n",strip=True)
        return with_description({**r,"_photos":product.get("image") or r.get("_photos") or []},desc)
    def repair_one(r):
        try:
            return collect_photos(r)
        except (OSError, ValueError, TypeError, AttributeError):
            return []
    def repair_content(r):
        try:
            enriched = hydrate(r)
            if not enriched["description"]:
                return r,[]
            return enriched,repair_one(enriched)
        except (OSError, ValueError, TypeError, AttributeError):
            return r,[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for r,images in pool.map(repair_content,repair):
            if images and len(images)>=r["image_count"]:
                restored[r["id"]] = with_photos(r,images,root,publish)
            else:
                held_existing.append(r["id"])
    pending = [] if dedupe_only or (only and "Facebook Marketplace" not in only) else [r for r in rows if r.get("source")=="Facebook Marketplace" and r.get("import_schema") != 3 and not r.get("gone")]
    if not facebook_media:
        pending = pending[:20]
    for r in pending:
        try:
            description, photos = fb_details(fb_open(r["url"]))
        except (OSError, ValueError):
            print("facebook media skipped", r["id"], flush=True)
            continue
        current = r.get("description") or ""
        refreshed = dict(r)
        placeholder = "search-card" in current or "placeholder price" in current
        if description and (placeholder or len(description) > len(current) + 30):
            refreshed = with_description(refreshed, description)
        if photos:
            refreshed["_photos"] = photos
            images = repair_one(refreshed)
            if not images:
                print("facebook media no-photo", r["id"], flush=True)
                continue
            refreshed = with_photos(refreshed, images, root, publish)
        elif not description:
            refreshed = {**r, "import_schema": 3}
            restored[r["id"]] = refreshed
            continue
        refreshed["import_schema"] = 3
        if refreshed.get("excerpt"):
            refreshed["detail"] = refreshed["excerpt"]
        refreshed.pop("_photos", None)
        restored[r["id"]] = refreshed
        print("facebook media", refreshed.get("image_count"), refreshed.get("title","")[:70], flush=True)
    source_items = [(name, fn) for name, fn in SOURCES.items() if not only or name in only]
    sources = () if dedupe_only else (("Web", google),) if web_only else (() if photos_only or facebook_media else source_items)
    for name, adapter in sources:
        if name in PAUSED_SOURCES:
            report[name] = {"status":"paused_pending_permission","added":0}
            continue
        try:
            incoming = list(adapter(known))
            report[name] = {"status":"ok","added":0,"held_no_photo":0,"held_no_description":0}
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            report[name] = {"status":"failed","error":str(exc)[:200],"added":0}
            continue
        incoming = sorted((r for r in incoming if r), key=lambda r:r["sort_date"], reverse=True)
        for r in incoming:
            if not r or key(name,r["url"]) in known or canonical_url(r.get("url")) in {canonical_url(old.get("url")) for old in rows} or r["id"] in ids or fingerprint(r) in fingerprints:
                continue
            if any(same_listing(r, old) for old in list(rows) + new):
                report[name]["held_duplicate"] = report[name].get("held_duplicate", 0) + 1
                report[name].setdefault("duplicate_titles", []).append(r.get("title", "")[:90])
                continue
            if r.get("posted_on") and r["posted_on"] < baseline:
                continue
            if unwanted(r):
                report[name]["held_filtered"] = report[name].get("held_filtered", 0) + 1
                report[name].setdefault("filtered", []).append({"title": r.get("title", "")[:90], "url": r.get("url", "")})
                continue
            bk, tx = bucket(r), comparable_title(r)
            if len(tx) >= 8 and any(SequenceMatcher(None, tx, old).ratio() >= .88 for old in similar.get(bk,[])):
                report[name]["held_duplicate"] = report[name].get("held_duplicate", 0) + 1
                report[name].setdefault("duplicate_titles", []).append(r.get("title", "")[:90])
                continue
            if any(is_duplicate(r, old) for old in priced):
                report[name]["held_duplicate"] = report[name].get("held_duplicate", 0) + 1
                report[name].setdefault("duplicate_titles", []).append(r.get("title", "")[:90])
                continue
            if not r.get("description") and name=="Bob Shop":
                try:
                    r = hydrate(r)
                except (OSError, ValueError, TypeError, AttributeError):
                    pass
            if not r.get("description"):
                report[name]["held_no_description"] += 1
                continue
            images = repair_one(r)
            if not images:
                report[name]["held_no_photo"] += 1
                report[name].setdefault("held", []).append({"title": r.get("title", "")[:90], "url": r.get("url", "")})
                continue
            r = with_photos(r,images,root,publish)
            if r.get("price_zar") and r.get("location"):
                similar.setdefault(bk,[]).append(tx)
            if r.get("price_zar"):
                priced.append(r)
            known.add(key(name,r["url"]))
            fingerprints.add(fingerprint(r))
            ids.add(r["id"])
            new.append(r)
            report[name]["added"] += 1
            report[name].setdefault("added_titles", []).append(r.get("title", "")[:90])
    if len(new) > 150:
        raise ValueError(f"refusing unexpected bulk addition of {len(new)} adverts")
    updated = [restored.get(r["id"],r) for r in rows]
    if publish and dropped:
        for old in dropped:
            dest = root / "l" / old["id"]
            if dest.is_dir():
                shutil.rmtree(dest)
        report["duplicates"] = {"removed": len(dropped), "titles": [old.get("title", "")[:80] for old in dropped]}
    if publish and (new or restored or dropped):
        example = root/"l"/rows[0]["id"]/"index.html"
        template = example.read_text().split('<main class="mp-wrap">',1)[0]
        if any(x not in template for x in ('<title>','<link rel="canonical"','</header>')):
            raise ValueError("unexpected detail template")
        for r in new+list(restored.values()):
            dest = root/"l"/r["id"]
            dest.mkdir(exist_ok=True)
            atomic(dest/"index.html",render_detail(r,template))
        data = json.dumps(new+updated, ensure_ascii=False, allow_nan=False)
        atomic(path,data+"\n")
    if publish:
        final = new + updated
        data = json.dumps(final, ensure_ascii=False, allow_nan=False)
        when = dt.datetime.now(ZoneInfo("Africa/Johannesburg"))
        if new or restored or dropped or json.loads(match[0].removeprefix(match[1]).removesuffix(match[2])) != rows:
            full_html = EMBEDDED.sub(lambda m:m[1]+data.replace("<","\\u003c")+m[2],source_html,count=1)
        else:
            full_html = source_html
        full_html = stamp_snapshot(full_html, final, when)
        atomic(index,full_html)
    status = {"time":dt.datetime.now(ZoneInfo("Africa/Johannesburg")).isoformat(),
              "publish":publish,"existing":len(rows),"new":len(new),"restored_photos":len(restored),
              "legacy_missing_photos":held_existing,"sources":report}
    report_name = "last-photo-repair.json" if photos_only else "last-run.json" if publish else "last-preview.json"
    atomic(state/report_name,json.dumps(status,indent=2)+"\n")
    print(json.dumps(status),flush=True)
    if not publish:
        for r in new:
            print(r["source"],r["title"],r["price_label"],r["url"],sep=" | ",flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("/var/www/sailingsa/marketplace"))
    p.add_argument("--state",type=Path,default=Path("/var/lib/sailingsa/marketplace-refresh"))
    p.add_argument("--publish",action="store_true")
    p.add_argument("--photos-only",action="store_true")
    p.add_argument("--facebook-media",action="store_true")
    p.add_argument("--web-only",action="store_true")
    p.add_argument("--dedupe-only",action="store_true")
    p.add_argument("--only",action="append",default=[])
    args = p.parse_args()
    args.state.mkdir(parents=True,exist_ok=True)
    with (args.state/"refresh.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(args.root,args.state,args.publish,args.photos_only,args.facebook_media,args.web_only,args.dedupe_only,args.only)


if __name__ == "__main__":
    main()
