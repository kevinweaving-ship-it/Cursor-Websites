#!/usr/bin/env python3
"""Save RCYC Ullman / ladies PDF sources + URLs for phase-2 OCR ingest."""
from __future__ import annotations

import re
import ssl
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

_DEPLOY = Path(__file__).resolve().parent
if str(_DEPLOY) not in sys.path:
    sys.path.insert(0, str(_DEPLOY))

from results_source_stash import save_source  # noqa: E402

SSL = ssl._create_unverified_context()
UA = {"User-Agent": "SailingSA-rcyc-stash/1.0"}
PAGES = (
    "https://rcyc.co.za/ladies-race-results-2025/",
    "https://rcyc.co.za/23-05-2026-ullman-sails-series-day-1-results/",
    "https://rcyc.co.za/24-10-2026-womens-series-day-2-results/",
)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, context=SSL, timeout=30) as resp:
        return resp.read()


def main() -> int:
    saved = 0
    for page in PAGES:
        try:
            html = fetch(page).decode("utf-8", "replace")
        except Exception as exc:
            save_source(page, "rcyc_page_fail", [str(exc)])
            print("FAIL", page, exc, flush=True)
            continue
        save_source(page, "rcyc_page", ["image_pdf_or_html"], data=html.encode("utf-8"), label=page)
        saved += 1
        hrefs = re.findall(r'href=["\']([^"\']+\.pdf)["\']', html, re.I)
        for href in hrefs:
            if not re.search(r"ullman|ladies|women|spin|race|result", href, re.I):
                continue
            pdf_url = urljoin(page, href)
            try:
                data = fetch(pdf_url)
            except Exception as exc:
                save_source(pdf_url, "rcyc_pdf_fail", [str(exc)], extra={"page": page})
                print("PDF_FAIL", pdf_url, exc, flush=True)
                continue
            save_source(pdf_url, "rcyc_pdf", ["ocr_phase2"], data=data, extra={"page": page})
            saved += 1
            print("SAVED", pdf_url, len(data), flush=True)
        print("PAGE", page, "pdfs", len(hrefs), flush=True)
    print("stashed", saved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
