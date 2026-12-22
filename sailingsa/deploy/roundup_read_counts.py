#!/usr/bin/env python3
"""Collect verified roundup opens and retain legacy request diagnostics."""
import fcntl
import gzip
import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path("/var/tmp/sailingsa_roundup_reads.json")
LINE_RE = re.compile(r'\[(?P<ts>[^\]]+)\] "(?P<req>[^"]*)" (?P<status>\d{3})')
ISSUE_RE = re.compile(r"^/sailing-roundup/issues/(\d{4}-\d{2}-\d{2})/?$")


def iter_lines(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", errors="replace") as handle:
        for line in handle:
            yield line


def parse_ts(raw: str):
    return datetime.strptime(raw, "%d/%b/%Y:%H:%M:%S %z")


def write_navigation_counts():
    now = datetime.now(timezone.utc)
    local = now.astimezone(ZoneInfo("Africa/Johannesburg"))
    windows = {
        "today": local.replace(hour=0, minute=0, second=0, microsecond=0),
        "live": now - timedelta(hours=1),
        "24h": now - timedelta(hours=24),
        "7d": now - timedelta(days=7),
        "30d": now - timedelta(days=30),
        "ever": datetime.min.replace(tzinfo=timezone.utc),
    }
    counts = {name: defaultdict(int) for name in windows}
    marker = Path("/var/lib/sailingsa-roundup-navigation-start")
    cutoff = datetime.fromtimestamp(marker.stat().st_mtime, timezone.utc)

    def record_open(date, when):
        for name, start in windows.items():
            if start <= when <= now:
                counts[name][date] += 1

    # The existing document tracker wrote signed-in edition visits before
    # Nginx began recording document navigations. Count only the pre-cutover
    # rows here so a visit cannot be counted by both sources.
    historical_query = f"""
        SELECT substring(path FROM '/issues/([0-9-]+)'),
               extract(epoch FROM occurred_at)
        FROM public.public_page_hits
        WHERE path ~ '^/sailing-roundup/issues/[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}/?$'
          AND visitor_id LIKE 'sess:%'
          AND occurred_at < '{cutoff.isoformat()}'::timestamptz
        ORDER BY occurred_at
    """
    historical = subprocess.run(
        ["/usr/sbin/runuser", "-u", "postgres", "--", "/usr/bin/psql", "-XAt",
         "-v", "ON_ERROR_STOP=1", "-d", "sailors_master", "-c", historical_query],
        check=True, capture_output=True, text=True, timeout=15,
    )
    history_from = None
    for row in historical.stdout.splitlines():
        date, epoch = row.split("|")
        when = datetime.fromtimestamp(float(epoch), timezone.utc)
        if history_from is None:
            history_from = when.astimezone(local.tzinfo).date().isoformat()
        record_open(date, when)

    log_paths = [
        *Path("/var/log/nginx").glob("sailingsa-roundup-navigation.log*"),
        *Path("/var/log/sailingsa-roundup").glob("navigation.log*"),
    ]
    for path in log_paths:
        try:
            for line in iter_lines(path):
                record = LINE_RE.search(line)
                if not record or line.rsplit(' "', 1)[-1].startswith("curl/"):
                    continue
                parts = record.group("req").split()
                if len(parts) < 2:
                    continue
                issue = ISSUE_RE.fullmatch(parts[1].split("?", 1)[0])
                if not issue:
                    continue
                try:
                    when = parse_ts(record.group("ts"))
                except ValueError:
                    continue
                if when >= cutoff:
                    record_open(issue.group(1), when)
        except FileNotFoundError:
            # Logrotate may rename the file between glob and open.
            # Keep the last complete snapshot and retry on the next run.
            raise RuntimeError(f"Navigation log rotated while collecting: {path}")

    navigation_from = cutoff.astimezone(local.tzinfo).date().isoformat()
    # Landing circle and /traffic read these buckets. Publish the cumulative
    # total of stored document opens (navigation log after the cutover, plus
    # signed-in public_page_hits before it). Do not publish the today/24h
    # window: that counter resets and is not the stored total.
    cumulative = counts['ever']
    for name in list(counts):
        counts[name] = cumulative
    for path, payload in (
        (Path("/var/tmp/sailingsa_roundup_navigation.json"), {
            "built_at": now.isoformat(), "covered_from": navigation_from,
            "signed_in_history_from": history_from, "navigation_by_range": counts,
        }),
        (Path("/var/www/sailingsa/js/roundup-today.json"), {
            "date": local.date().isoformat(), "by_date": counts["today"],
            "recorded_by_date": counts["ever"],
        }),
    ):
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        tmp.chmod(0o644)
        tmp.replace(path)


def main():
    write_navigation_counts()
    now = datetime.now(timezone.utc)
    windows = {
        "live": timedelta(hours=1),
        "24h": timedelta(days=1),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
    }
    landing = {key: 0 for key in ("live", "24h", "7d", "30d", "ever")}
    editions = {key: defaultdict(int) for key in landing}
    oldest = None
    files = sorted(Path("/var/log/nginx").glob("access.log*"))
    for path in files:
        for line in iter_lines(path):
            if "GET /" not in line:
                continue
            matched = LINE_RE.search(line)
            if not matched or matched.group("status") != "200":
                continue
            req = matched.group("req")
            parts = req.split(" ")
            if len(parts) < 2 or parts[0] != "GET":
                continue
            url_path = parts[1].split("?", 1)[0]
            if url_path in ("/", "/index.html"):
                kind = "home"
            else:
                issue = ISSUE_RE.match(url_path)
                if not issue:
                    continue
                kind = issue.group(1)
            try:
                when = parse_ts(matched.group("ts"))
            except ValueError:
                continue
            if oldest is None or when < oldest:
                oldest = when
            age = now - when
            landing_bucket = landing if kind == "home" else None
            edition_key = None if kind == "home" else kind
            for name, span in (("ever", None),) + tuple(windows.items()):
                if span is not None and age > span:
                    continue
                if landing_bucket is not None:
                    landing[name] += 1
                else:
                    editions[name][edition_key] += 1
    payload = {
        "built_at": now.isoformat(),
        "covered_from": oldest.date().isoformat() if oldest else None,
        "landing_raw": landing,
        "editions_raw": {name: dict(rows) for name, rows in editions.items()},
    }
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    tmp.chmod(0o644)
    tmp.replace(OUT)
    print(
        "wrote",
        OUT,
        "home30",
        landing["30d"],
        "issues30",
        sum(editions["30d"].values()),
        "from",
        payload["covered_from"],
    )


if __name__ == "__main__":
    with Path("/run/lock/sailingsa-roundup-reads.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        main()
