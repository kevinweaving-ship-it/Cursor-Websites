"""GSC daily workflow — constants. No secrets."""

from __future__ import annotations

import sys
from pathlib import Path

SITE = "https://sailingsa.co.za"
SITE_SLASH = "https://sailingsa.co.za/"
GSC_HOME = "https://search.google.com/search-console"
GSC_RESOURCE = "sc-domain:sailingsa.co.za"
GSC_PAGES = (
    "https://search.google.com/search-console/index"
    "?resource_id=sc-domain%3Asailingsa.co.za"
)
GSC_PAGES_DOMAIN = GSC_PAGES
GSC_PAGES_URLPREFIX = (
    "https://search.google.com/search-console/index"
    "?resource_id=https%3A%2F%2Fsailingsa.co.za%2F"
)

UA = "SailingSA-GSC-Daily/1.0"

ISSUES = [
    {"key": "redirect_error", "label": "Redirect error", "aliases": ["Redirect error"]},
    {
        "key": "other_4xx",
        "label": "Blocked due to other 4xx issue",
        "aliases": ["Blocked due to other 4xx issue", "Blocked due to other 4xx", "Other 4xx"],
    },
    {"key": "soft_404", "label": "Soft 404", "aliases": ["Soft 404"]},
    {
        "key": "forbidden_403",
        "label": "Blocked due to access forbidden (403)",
        "aliases": ["Blocked due to access forbidden (403)", "Blocked due to access forbidden", "403"],
    },
    {"key": "server_error_5xx", "label": "Server error (5xx)", "aliases": ["Server error (5xx)", "5xx"]},
    {"key": "page_with_redirect", "label": "Page with redirect", "aliases": ["Page with redirect"]},
    {"key": "not_found_404", "label": "Not found (404)", "aliases": ["Not found (404)", "404"]},
    {
        "key": "excluded_noindex",
        "label": "Excluded by ‘noindex’ tag",
        "aliases": ["Excluded by ‘noindex’ tag", "Excluded by 'noindex' tag", "Excluded by noindex", "noindex"],
    },
    {
        "key": "duplicate_no_canonical",
        "label": "Duplicate without user-selected canonical",
        "aliases": ["Duplicate without user-selected canonical", "Duplicate without canonical"],
    },
    {
        "key": "alternative_canonical",
        "label": "Alternate page with proper canonical tag",
        "aliases": [
            "Alternate page with proper canonical tag",
            "Alternative page with proper canonical",
            "Alternative canonical",
        ],
    },
]

# Read covers list/inspect/analytics. Submit/delete need the write scope.
GSC_OAUTH_SCOPE_READ = "https://www.googleapis.com/auth/webmasters.readonly"
GSC_OAUTH_SCOPE_WRITE = "https://www.googleapis.com/auth/webmasters"
GSC_OAUTH_SCOPE = GSC_OAUTH_SCOPE_WRITE
GSC_WEBMASTERS = "https://www.googleapis.com/webmasters/v3"
GSC_INSPECT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
INSPECT_BUDGET = 80
# Extra URL Inspection calls against the real sitemap (not the Page Indexing leftover list).
SITEMAP_COVERAGE_BUDGET = 40
SERVER_DATA_ROOT = Path("/var/lib/sailingsa/gsc-daily")
SERVER_SECRET_DIR = Path("/etc/sailingsa/gsc")
ROOT_SITEMAP = "https://sailingsa.co.za/sitemap.xml"
# SEO health (server collector). Do not loosen nginx scrape limits.
GOOGLEBOT_INACTIVE_HOURS = 48
SITEMAP_STALE_DAYS = 7
# Sustained Search Analytics drop vs the 7-day window ending 7 days earlier.
# Both ratios must breach, on two consecutive collector days, to alert.
PERF_CLICK_RATIO = 0.60
PERF_IMPR_RATIO = 0.75
PERF_SUSTAINED_DAYS = 2
NGINX_ACCESS_LOG_DIR = Path("/var/log/nginx")
OBSOLETE_SITEMAP_NAMES = (
    "sitemap-priority.xml",
    "sitemap-events.xml",
    "sitemaps.xml",
    "sitemap_index.xml",
)


def default_data_root() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "sailingsa" / "gsc-daily"
    return SERVER_DATA_ROOT


def server_data_root() -> Path:
    return SERVER_DATA_ROOT


def run_dir(day: str, root: Path | None = None) -> Path:
    return (root or default_data_root()) / day


# Visible Search Console UI (Request indexing). Never export this profile.
GSC_CHROME_PROFILE_LINUX = Path("/root/gsc-oauth-chrome")
GSC_CDP_PORT = 9333
GSC_INSPECT_UI = (
    "https://search.google.com/search-console/inspect"
    "?resource_id=sc-domain%3Asailingsa.co.za"
)
MANUAL_INDEX_LOCK = "manual-index.lock"
STARVE_AFTER_HOURS = 36
IMMINENT_REGATTA_DAYS = 14
RECENT_ROUNDUP_DAYS = 7
REQUEST_DEDUP_HOURS = 12
