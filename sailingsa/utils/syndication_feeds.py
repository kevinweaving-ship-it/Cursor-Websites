"""Build public RSS from SailingSA's published regattas and roundup issues."""
import json
import logging
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

ATOM = "http://www.w3.org/2005/Atom"
ET.register_namespace("atom", ATOM)
LOG = logging.getLogger(__name__)
HUB_URL = "https://pubsubhubbub.appspot.com/"


def _notify_hub(feed_url):
    body = urllib.parse.urlencode({
        "hub.mode": "publish",
        "hub.url": feed_url,
    }).encode("utf-8")
    req = urllib.request.Request(
        HUB_URL,
        data=body,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except Exception:
        LOG.exception("WebSub hub ping failed for %s", feed_url)


def write_feed(directory, base, filename, title, description, destination, items, write):
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = title
    ET.SubElement(channel, "link").text = base + destination
    ET.SubElement(channel, "description").text = description
    ET.SubElement(channel, "language").text = "en-ZA"
    ET.SubElement(channel, f"{{{ATOM}}}link", href=base + "/" + filename,
                  rel="self", type="application/rss+xml")
    ET.SubElement(channel, f"{{{ATOM}}}link", href=HUB_URL, rel="hub")
    for url, headline, excerpt, published in items:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = headline
        ET.SubElement(item, "link").text = url
        ET.SubElement(item, "guid", isPermaLink="true").text = url
        ET.SubElement(item, "pubDate").text = format_datetime(published)
        ET.SubElement(item, "description").text = excerpt
    path = directory / filename
    xml = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode() + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != xml:
        write(str(path), xml)
        _notify_hub(base + "/" + filename)


def _roundup_rss_published(issue, data, now):
    """Monday 06:00 SAST, or the live-special updated_at when that Monday is still ahead."""
    monday_pub = datetime.fromisoformat(f"{issue}T06:00:00+02:00")
    if monday_pub <= now:
        return monday_pub
    data = data or {}
    stamps = [str(data.get("updated_at") or "")[:10]]
    if str(data.get("status") or "").lower() == "live":
        stamps.append(str(now.astimezone(ZoneInfo("Africa/Johannesburg")).date()))
    for art in data.get("articles") or []:
        if isinstance(art, dict):
            stamps.append(str(art.get("published_at") or "")[:10])
    for raw in stamps:
        if len(raw) != 10:
            continue
        try:
            dt = datetime.fromisoformat(f"{raw}T12:00:00+02:00")
        except ValueError:
            continue
        if dt <= now:
            return dt
    return None


def publish_feeds(db, out_dir, base, reg_entries, roundup_items, write):
    directory = Path(out_dir)
    urls = {path.removeprefix("/regatta/"): lastmod for path, lastmod in reg_entries}
    with db.cursor() as cursor:
        cursor.execute("""
            SELECT regatta_id, event_name, host_club_name, start_date, end_date,
                   created_at, result_status,
                   EXISTS (SELECT 1 FROM results r WHERE r.regatta_id = regattas.regatta_id)
            FROM regattas WHERE regatta_id = ANY(%s)
        """, (list(urls),))
        records = cursor.fetchall()

    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo("Africa/Johannesburg")).date()
    events = []
    for slug, name, host, start, end, created, status, has_results in records:
        if not name or not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
            continue
        url = base + "/regatta/" + slug
        updated = datetime.fromisoformat(urls[slug]).replace(tzinfo=timezone.utc)
        if updated < now - timedelta(days=90):
            continue
        published = created or updated
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        published = max(published, updated)
        if has_results:
            label = (status or "Results available").strip()
            action = "Full results on SailingSA"
        else:
            last_day = end or start
            if last_day and last_day < today:
                label = "Awaiting results"
            elif start and start <= today:
                label = "Scheduled for today"
            else:
                label = "Upcoming event"
            action = "Event details on SailingSA"
        dates = " to ".join(str(day) for day in dict.fromkeys((start, end)) if day)
        excerpt = ". ".join(str(field) for field in (label, host, dates, action) if field) + "."
        events.append((updated, url, name.strip(), excerpt, min(published, now)))

    roundups = []
    for metadata in roundup_items[:30]:
        issue = metadata["monday"]
        headline = metadata["title"]
        excerpt = "Read the full weekly sailing roundup on SailingSA."
        issue_file = directory / metadata["path"].lstrip("/") / "issue.json"
        data = {}
        if issue_file.is_file():
            data = json.loads(issue_file.read_text(encoding="utf-8"))
            articles = data.get("articles") or []
            headlines = [a.get("editorial_headline") or a.get("headline") for a in articles[:4]]
            subjects = [str(item).strip() for item in headlines if item and item != data.get("title")]
            if subjects:
                excerpt = " · ".join(dict.fromkeys(subjects)) + ". " + excerpt
        published = _roundup_rss_published(issue, data, now)
        if published:
            roundups.append((base + metadata["path"], headline, excerpt, published))

    recent = [(url, title, excerpt, published)
              for _, url, title, excerpt, published in sorted(events, reverse=True)[:80]]
    write_feed(directory, base, "regattas.rss", "SailingSA Regattas and Results",
               "New South African sailing events and results. Excerpts may be reused with a link to SailingSA.",
               "/events", recent, write)
    write_feed(directory, base, "roundups.rss", "SailingSA Weekly Roundup",
               "Weekly South African sailing news. Excerpts may be reused with a link to SailingSA.",
               "/sailing-roundup/", roundups, write)
