"""Public sailor URLs are /sailor/{name} only. Never SAS-id or name-id aliases."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = (
    "base + '-' + sid",
    "base + '-' + id",
    "String(cid) + '-' + slug",
    "c.class_id) + '-' + sg",
)


def _fn_src(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.find(f"def {name}")
    assert start >= 0, f"{path} missing {name}"
    nxt = text.find("\ndef ", start + 1)
    return text[start:nxt if nxt > 0 else start + 800]


def test_canonical_slug_never_appends_sas_id():
    for rel in ("api.py", "api/api.py"):
        src = _fn_src(ROOT / rel, "_sailor_canonical_slug")
        assert "name only" in src or "name-only" in src.lower()
        assert 'f"{base}-{sas_id}"' not in src
        assert "sailor-{sas_id}" not in src


def test_no_frontend_mints_name_id_sailor_urls():
    hits = []
    for path in list(ROOT.glob("*.html")) + list(ROOT.glob("*.js")):
        hits.extend(_scan(path))
    for folder in (
        ROOT / "js",
        ROOT / "sailingsa" / "frontend",
        ROOT / "sailingsa" / "frontend" / "js",
    ):
        if not folder.is_dir():
            continue
        for path in list(folder.glob("*.js")) + list(folder.glob("*.html")):
            hits.extend(_scan(path))
    assert hits == [], "name-id sailor hrefs still minted: " + "; ".join(hits)


def _scan(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    out = []
    for needle in FORBIDDEN:
        if needle in text:
            out.append(f"{path.relative_to(ROOT)}:{needle}")
    return out


if __name__ == "__main__":
    test_canonical_slug_never_appends_sas_id()
    test_no_frontend_mints_name_id_sailor_urls()
    print("ok")
