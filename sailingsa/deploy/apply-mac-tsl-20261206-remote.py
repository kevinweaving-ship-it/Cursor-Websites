#!/usr/bin/env python3
"""Run on the SailingSA box as root, after the snapshot tarball exists.

Does not replace api.py from git. Inserts one script branch, copies the
cropped TSL hero onto the 7 Dec roundup TSL story only, and registers
WhatsApp photos for 2026-12-06-mac-tsl onto the media card.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RID = "2026-12-06-mac-tsl"
HERO_NAME = "2026-12-06-mac-tsl-hero.jpg"
HYC_SHA = "2bd6695af4bb975d0a402f6c8af661783bcbfa80e7821078d8c293dc576194fd"
SCRIPT_TAG = '<script src="/js/mac-tsl-20261206-live.js?v=20261207a" defer></script>'
BRANCH = '''        elif str(regatta_id) == "2026-12-06-mac-tsl":
            mm_card = ""
            mm_card_script = (
                '<script src="/js/mac-tsl-20261206-live.js?v=20261207a" defer></script>'
            )
'''
MAC_TSL_RETURN = "return id === '2026-10-17-mac-tsl-wc-team-sailing' || id === '2026-12-06-mac-tsl';"
STAMP = datetime.now().strftime("%Y%m%d_%H%M%S")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def backup(path: Path) -> Path:
    dest = path.with_name(path.name + f".bu_tsl_{STAMP}")
    shutil.copy2(path, dest)
    print(f"backup {dest}")
    return dest


def find_roundup() -> Path:
    hits = list(Path("/var/www").rglob("sailing-roundup/issues/2026-12-07/index.html"))
    if not hits:
        raise SystemExit("roundup index not found")
    return hits[0].parent


def patch_api(api: Path) -> None:
    text = api.read_text(encoding="utf-8", errors="replace")
    if "2026-12-06-mac-tsl" in text and "mac-tsl-20261206-live.js" in text:
        print("api.py already has the TSL script branch")
        return
    anchor = 'elif str(regatta_id) == "2026-12-30-hyc-sonnet-nationals":'
    idx = text.find(anchor)
    if idx < 0:
        raise SystemExit("live api.py has no sonnet nationals branch to insert after")
    # end of this elif: next line that starts a sibling elif/if at the same indent
    rest = text[idx + len(anchor):]
    m = re.search(r"\n        elif |\n        if ", rest)
    if not m:
        raise SystemExit("could not find the end of the sonnet branch")
    insert_at = idx + len(anchor) + m.start()
    new = text[:insert_at] + "\n" + BRANCH.rstrip("\n") + text[insert_at:]
    subprocess.call(["chattr", "-i", str(api)])
    backup(api)
    api.write_text(new, encoding="utf-8")
    try:
        subprocess.check_call(["python3", "-m", "py_compile", str(api)])
    except subprocess.CalledProcessError:
        print("py_compile failed; restoring api.py")
        # caller backup is newest bu file
        baks = sorted(api.parent.glob(api.name + f".bu_tsl_{STAMP}"))
        if baks:
            shutil.copy2(baks[-1], api)
        subprocess.call(["chattr", "+i", str(api)])
        raise
    subprocess.call(["chattr", "+i", str(api)])
    print("api.py patched and re-locked")


def patch_card_js(path: Path) -> None:
    if not path.is_file():
        print("missing", path)
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    old = "return id === '2026-10-17-mac-tsl-wc-team-sailing';"
    if MAC_TSL_RETURN in text:
        print("card js already knows", RID)
        return
    if old not in text:
        raise SystemExit(f"isMacTsl return not found in {path}")
    backup(path)
    path.write_text(text.replace(old, MAC_TSL_RETURN, 1), encoding="utf-8")
    print("patched", path)


def jpeg_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    i = 2
    while i < len(data) - 8:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 7:i + 9], "big")
            return w, h
        if marker in (0xD8, 0xD9):
            i += 2
            continue
        seglen = int.from_bytes(data[i + 2:i + 4], "big")
        i += 2 + seglen
    return 0, 0


def register_photos(static_dir: Path, photos: list[Path]) -> list[str]:
    added = []
    try:
        sys.path.insert(0, "/var/www/sailingsa")
        sys.path.insert(0, "/var/www/sailingsa/api")
        from sailingsa.backend import mm_event_clips as clips  # type: ignore
    except Exception as e:
        print("mm_event_clips import failed:", e)
        clips = None
    if clips is not None:
        for photo in photos:
            body = photo.read_bytes()
            try:
                clip = clips.clip_from_upload(
                    rid=RID,
                    filename=photo.name,
                    content_type="image/jpeg",
                    body=body,
                    thumb_body=None,
                    thumb_name="",
                    label=photo.stem.replace("_", " ")[:80],
                    started_at_raw="",
                    width=0,
                    height=0,
                    static_dir=static_dir,
                    rotation=0,
                )
            except Exception as e:
                print("clip_from_upload failed", photo, e)
                continue
            added.append(str(clip.get("play_url") or clip.get("id") or photo.name))
        return added
    # Fallback writer matching the public clips.json shape.
    folder = static_dir / "assets" / "mm-clips" / RID
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / "clips.json"
    data = {"videos": []}
    if manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf-8"))
    existing = {v.get("file_sha256") for v in data.get("videos") or []}
    for photo in photos:
        digest = sha256(photo)
        if digest in existing:
            print("already registered", photo)
            continue
        w, h = jpeg_size(photo)
        cid = "mmclip-" + digest[:12]
        dest = folder / f"{cid}.jpg"
        shutil.copy2(photo, dest)
        os.chmod(dest, 0o644)
        rel = f"/assets/mm-clips/{RID}/{cid}.jpg"
        data.setdefault("videos", []).append({
            "id": cid,
            "kind": "photo",
            "title": photo.stem.replace("_", " ")[:80],
            "fb_title": photo.stem.replace("_", " ")[:80],
            "fb_sub": "WhatsApp",
            "stamp": "WhatsApp",
            "started_at": "2026-12-06T12:00:00+02:00",
            "thumb": rel,
            "play_url": rel,
            "aspect": f"{w or 4} / {h or 3}",
            "width": w or 4,
            "height": h or 3,
            "rotation": 0,
            "file_sha256": digest,
            "pinned": False,
            "seq": len(data["videos"]),
        })
        added.append(rel)
        existing.add(digest)
    if added:
        backup(manifest) if manifest.is_file() else None
        manifest.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return added


def _db_media_paths() -> list[str]:
    """File paths stored against this regatta's WhatsApp messages. Empty if SQL is unavailable."""
    sql = (
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='event_whatsapp_messages' ORDER BY 1"
    )
    try:
        cols = subprocess.check_output(
            ["sudo", "-u", "postgres", "psql", "-d", "sailors_master", "-At", "-c", sql],
            text=True,
            stderr=subprocess.DEVNULL,
        ).split()
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("whatsapp table lookup skipped")
        return []
    print("event_whatsapp_messages columns:", " ".join(cols))
    if not cols:
        return []
    listed = ", ".join(cols)
    q = (
        "SELECT " + listed + " FROM public.event_whatsapp_messages "
        "WHERE regatta_id = '2026-12-06-mac-tsl' ORDER BY occurred_at NULLS LAST"
    )
    try:
        raw = subprocess.check_output(
            ["sudo", "-u", "postgres", "psql", "-d", "sailors_master", "-At", "-F", "\t", "-c", q],
            text=True,
            stderr=subprocess.STDOUT,
        )
    except subprocess.CalledProcessError as e:
        print("whatsapp query failed", e.output[-400:] if e.output else e)
        return []
    paths = re.findall(r"(?:/[\w./+-]+\.(?:jpe?g|png|webp))", raw, flags=re.I)
    print(f"db media paths: {len(paths)}")
    for line in raw.splitlines()[:40]:
        kind = line.split("\t")
        print("  row", " | ".join(part[:80] for part in kind[:6]))
    return paths


def find_whatsapp_photos() -> list[Path]:
    found: list[Path] = []
    for raw in _db_media_paths():
        path = Path(raw)
        if path.is_file():
            found.append(path)
    roots = [
        Path("/opt/sailingsa-whatsapp-poc"),
        Path("/opt/arial-whatsapp-poc"),
        Path("/var/www/sailingsa/assets/mm-clips"),
    ]
    for root in roots:
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            base = dirpath.lower()
            dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".git", "auth")]
            if "2026-12-06-mac-tsl" not in base:
                continue
            for name in filenames:
                low = name.lower()
                if not low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                    continue
                if low.endswith("2026-12-06-mac-tsl-hero.jpg"):
                    continue
                path = Path(dirpath) / name
                try:
                    if path.stat().st_size < 8000:
                        continue
                except OSError:
                    continue
                found.append(path)
    # de-dupe by hash
    uniq = []
    seen = set()
    for path in found:
        try:
            digest = sha256(path)
        except OSError:
            continue
        if digest in seen:
            continue
        seen.add(digest)
        uniq.append(path)
    print(f"whatsapp photo candidates: {len(uniq)}")
    for path in uniq:
        print("  ", path)
    return uniq


def patch_roundup(issue_dir: Path, hero_src: Path) -> None:
    hyc = issue_dir / "media" / "2026-12-05-hyc-club-racing-hero.jpg"
    if hyc.is_file() and sha256(hyc) != HYC_SHA:
        raise SystemExit(f"HYC hero hash changed before edit: {sha256(hyc)}")
    media = issue_dir / "media"
    media.mkdir(parents=True, exist_ok=True)
    dest = media / HERO_NAME
    shutil.copy2(hero_src, dest)
    os.chmod(dest, 0o644)
    hero_url = "media/" + HERO_NAME
    abs_url = "https://sailingsa.co.za/sailing-roundup/issues/2026-12-07/" + hero_url

    index = issue_dir / "index.html"
    html = index.read_text(encoding="utf-8", errors="replace")
    if "2026-12-05-hyc-club-racing-hero.jpg" not in html:
        raise SystemExit("HYC lead image missing from roundup HTML")
    marker = 'id="2026-12-06-mac-tsl"'
    pos = html.find(marker)
    if pos < 0:
        raise SystemExit("TSL story id missing")
    copy_at = html.find('<div class="copy">', pos)
    if copy_at < 0:
        raise SystemExit("TSL story copy block missing")
    if "2026-12-06-mac-tsl-hero.jpg" not in html[pos:copy_at + 200]:
        figure = (
            "<div class='photo-set hero-support'><figure data-role='hero'>"
            f'<img src="{hero_url}" alt="Team sailing boats at Milnerton Aquatic Club, 6 December 2026" style="object-fit:contain">'
            "<figcaption><a href=\"https://sailingsa.co.za/regatta/2026-12-06-mac-tsl\">MAC TSL</a> "
            "boats at Milnerton Aquatic Club, 6 December 2026.</figcaption></figure></div>\n"
        )
        backup(index)
        html = html[:copy_at] + figure + html[copy_at:]
        index.write_text(html, encoding="utf-8")
        print("inserted TSL story hero")
    else:
        print("TSL story hero already in HTML")

    issue_json = issue_dir / "issue.json"
    if issue_json.is_file():
        data = json.loads(issue_json.read_text(encoding="utf-8"))
        for article in data.get("articles") or []:
            if article.get("id") != RID and article.get("event_id") != RID:
                continue
            if article.get("layout") == "lead":
                continue
            article["hero_image"] = {
                "url": hero_url,
                "source_url": "https://sailingsa.co.za/regatta/2026-12-06-mac-tsl",
                "caption": "Team sailing boats at Milnerton Aquatic Club, 6 December 2026.",
                "credit": "SailingSA",
                "verification": "reviewed_source_and_pixels",
            }
            article["media_layout"] = "hero-support"
        # lead must stay HYC
        lead = (data.get("articles") or [None])[0]
        lead_url = ((lead or {}).get("hero_image") or {}).get("url") or ""
        if "hyc-club-racing-hero" not in lead_url:
            raise SystemExit(f"refusing to write issue.json; lead hero is {lead_url}")
        backup(issue_json)
        issue_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    for cards_path in (issue_dir / "cards.json", issue_dir.parent.parent / "cards.json"):
        if not cards_path.is_file():
            continue
        raw = json.loads(cards_path.read_text(encoding="utf-8"))
        changed = False
        def walk(node):
            nonlocal changed
            if isinstance(node, dict):
                if node.get("id") == RID and "image" in node:
                    if "hyc-club-racing" in str(node.get("image") or ""):
                        raise SystemExit("TSL card image points at the HYC hero")
                    node["image"] = abs_url
                    changed = True
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(raw)
        if changed:
            backup(cards_path)
            cards_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
            print("updated", cards_path)

    feed = issue_dir.parent.parent / "feed.json"
    if feed.is_file():
        feed_raw = feed.read_text(encoding="utf-8")
        if "2026-12-05-hyc-club-racing-hero.jpg" not in feed_raw.split("2026-12-07", 1)[-1][:2500] and "2026-12-05-hyc-club-racing-hero.jpg" not in feed_raw[:4000]:
            print("WARN feed.json lead image was not the expected HYC file in the first items")
        else:
            print("feed.json still names the HYC hero; left untouched")
    if hyc.is_file() and sha256(hyc) != HYC_SHA:
        raise SystemExit("HYC hero hash changed during edit")
    print("HYC hero unchanged", HYC_SHA)
    print("TSL hero", dest, sha256(dest))


def main() -> None:
    hero_src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/root/incoming/2026-12-06-mac-tsl-hero.jpg")
    if not hero_src.is_file():
        raise SystemExit(f"missing crop {hero_src}")
    snap = list(Path("/root").glob("backup_*.tar.gz"))
    if not snap:
        raise SystemExit("no /root/backup_*.tar.gz snapshot")
    print("snapshot", max(snap, key=lambda p: p.stat().st_mtime))

    js_src = Path("/root/incoming/mac-tsl-20261206-live.js")
    live_js = Path("/var/www/sailingsa/js/mac-tsl-20261206-live.js")
    if js_src.is_file():
        shutil.copy2(js_src, live_js)
        os.chmod(live_js, 0o644)
        print("installed", live_js)

    patch_card_js(Path("/var/www/sailingsa/js/mm-lipton-reels-card.js"))
    api = Path("/var/www/sailingsa/api/api.py")
    patch_api(api)
    issue_dir = find_roundup()
    print("roundup", issue_dir)
    patch_roundup(issue_dir, hero_src)

    static = Path("/var/www/sailingsa")
    photos = find_whatsapp_photos()
    added = register_photos(static, photos) if photos else []
    print("WHATSAPP_ADDED", json.dumps(added))
    subprocess.check_call(["systemctl", "restart", "sailingsa-api"])
    print("sailingsa-api restarted")


if __name__ == "__main__":
    main()
