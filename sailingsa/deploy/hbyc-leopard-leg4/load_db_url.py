#!/usr/bin/env python3
"""Print DATABASE_URL for wrapping scripts. Not for logs."""
from __future__ import annotations

from pathlib import Path


def find_db_url() -> str:
    url = ""
    svc = Path("/etc/systemd/system/sailingsa-api.service")
    text = svc.read_text() if svc.exists() else ""
    for line in text.splitlines():
        if line.strip().startswith("Environment="):
            body = line.split("=", 1)[1].strip().strip('"')
            if body.startswith("DATABASE_URL=") or body.startswith("DB_URL="):
                url = body.split("=", 1)[1].strip().strip('"')
        if line.strip().startswith("EnvironmentFile="):
            fp = Path(line.split("=", 1)[1].strip().lstrip("-"))
            if fp.exists():
                for ln in fp.read_text().splitlines():
                    if ln.startswith("DATABASE_URL=") or ln.startswith("DB_URL="):
                        url = ln.split("=", 1)[1].strip().strip('"').strip("'")
    if not url:
        for cand in (
            "/var/www/sailingsa/api/.env",
            "/var/www/sailingsa/.env",
            "/etc/sailingsa.env",
        ):
            p = Path(cand)
            if not p.exists():
                continue
            for ln in p.read_text().splitlines():
                if ln.startswith("DATABASE_URL=") or ln.startswith("DB_URL="):
                    return ln.split("=", 1)[1].strip().strip('"').strip("'")
    return url


if __name__ == "__main__":
    u = find_db_url()
    if not u:
        raise SystemExit("no db url")
    print(u)
