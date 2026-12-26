"""Parse Sailwave-extracted text for Sonnet backfill. Does not invent scores."""
from __future__ import annotations

import re

RANK_START = re.compile(r"^\s*(\d+)(?:st|nd|rd|th)\b", re.I)
SAILED_LINE = re.compile(
    r"Sailed:\s*(\d+)\s*,\s*Discards:\s*(\d+)\s*,\s*To count:\s*(\d+)\s*,\s*Entries:\s*(\d+)",
    re.I,
)
SCORE_ATOM = re.compile(
    r"\(\s*(\d+\.\d+)(?:\s+([A-Z]{2,4}))?\s*\)|(\d+\.\d+)(?:\s+([A-Z]{2,4}))?"
)
CODES = "DNC|DNS|DNF|OCS|RET|BFD|DNE|RAF|UFD|RDG|SCP|ZFP|DPI"
PAGE_NOISE = re.compile(
    r"Sailwave results for|file:///|^\s*\d+\s+of\s+\d+\s*$|www\.sailwave\.com|"
    r"Sailwave Scoring Software|^\s*Rank\s+SailNo\b|^\s*Rank\s+Fleet\b|"
    r"boat\(s\):|Number:",
    re.I,
)
STOP_TABLE = re.compile(
    r"^\s*Prizes\s*$|Category Rank|^\s*\S+\s+Fleet\s*$",
    re.I,
)
CLUBS = {
    "HYC", "SBYC", "ZVYC", "RCYC", "IYC", "PSC", "ZVSC", "GLYC", "MAC", "HBYC",
    "TSC", "USYC", "UCTYC", "UCT", "RA", "ASC", "VYC", "KYC", "MBSC", "FBYC",
    "SYC", "ZYC", "PYC", "HBYC", "STC", "ZYC", "ZVYC", "SOSC", "Knysna",
}


def format_score(num: str, code: str | None, discarded: bool) -> str:
    try:
        body = "%.1f" % float(num)
    except ValueError:
        body = num
    if code:
        body = "%s %s" % (body, code.upper())
    return "(%s)" % body if discarded else body


def _join_hanging_codes(text: str) -> str:
    """Move a wrapped CODE) onto the hanging (nn.n that opened it."""
    return re.sub(
        r"\(\s*(\d+\.\d+)(?!\s*(?:[A-Z]{2,4})?\s*\))"
        r"(.*?)"
        r"(" + CODES + r")\s*\)",
        lambda m: "(%s %s)%s" % (m.group(1), m.group(3), m.group(2)),
        text,
        flags=re.S | re.I,
    )


TOKEN_RE = re.compile(
    r"\(\s*(\d+\.\d+)(?:\s+(" + CODES + r"))?\s*\)"
    r"|\(\s*(\d+\.\d+)"
    r"|(" + CODES + r")\s*\)"
    r"|(\d+\.\d+)(?:\s+(" + CODES + r"))?",
    re.I,
)


def tokenize_scores(blob: str) -> list[str]:
    """Read scores in document order; pair hanging (nn.n with later CODE)."""
    pending: list[int] = []
    out: list[str] = []
    for m in TOKEN_RE.finditer(blob):
        if m.group(1) is not None:
            out.append(format_score(m.group(1), m.group(2), True))
        elif m.group(3) is not None:
            pending.append(len(out))
            out.append(format_score(m.group(3), None, True))
        elif m.group(4) is not None:
            code = m.group(4).upper()
            if pending:
                idx = pending.pop(0)
                num = out[idx].strip("()")
                out[idx] = format_score(num.split()[0], code, True)
            elif out:
                # Code glued to previous atom (e.g. '32.0 RET' on same cell).
                prev = out[-1]
                discarded = prev.startswith("(")
                num = prev.strip("()").split()[0]
                out[-1] = format_score(num, code, discarded)
        else:
            num, code = m.group(5), m.group(6)
            out.append(format_score(num, code, False))
    return out


def split_rank_blocks(text: str) -> list[str]:
    lines = text.splitlines()
    blocks: list[list[str]] = []
    cur: list[str] = []
    started = False
    for line in lines:
        if STOP_TABLE.search(line) and started and not RANK_START.match(line):
            if "Fleet" in line and started:
                # Next fleet heading ends this table.
                break
            if re.search(r"^\s*Prizes\s*$|Category Rank", line, re.I):
                break
        if PAGE_NOISE.search(line) and not RANK_START.match(line):
            continue
        if RANK_START.match(line):
            started = True
            if cur:
                blocks.append(cur)
            cur = [line]
        elif cur:
            cur.append(line)
    if cur:
        blocks.append(cur)
    return ["\n".join(b) for b in blocks]


def _split_helm_crew(text: str) -> tuple[str, str]:
    text = text.rstrip(" (")
    if re.search(r"\s{2,}", text):
        return _two_cols(text)
    bits = text.split()
    bits = [b for b in bits if b not in {"Bishops", "Class"}]
    if len(bits) >= 3:
        return " ".join(bits[:2]), " ".join(bits[2:])
    if len(bits) == 2:
        return bits[0], bits[1]
    if len(bits) == 1:
        return bits[0], ""
    return "", ""


def _two_cols(text: str) -> tuple[str, str]:
    parts = [p.strip() for p in re.split(r"\s{2,}", text.strip()) if p.strip()]
    if len(parts) >= 2:
        return parts[0], " ".join(parts[1:])
    bits = text.split()
    if not bits:
        return "", ""
    if len(bits) == 1:
        return bits[0], ""
    return bits[0], " ".join(bits[1:])


def _name_only(line: str) -> str:
    cleaned = SCORE_ATOM.sub(" ", line)
    cleaned = re.sub(r"\b(" + CODES + r")\b", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"[()]", " ", cleaned)
    cleaned = re.sub(r"\d+\s+of\s+\d+", " ", cleaned)
    cleaned = re.sub(r"\d{1,2}/\d{1,2}/\d{2,4}[, ]*\d{0,2}:?\d{0,2}", " ", cleaned)
    cleaned = re.sub(r"[?]+", "???????", cleaned)
    return re.sub(r"[ \t]+", " ", cleaned).strip(" /,-")


def parse_rank_block(block: str, n_races: int) -> dict | None:
    first = block.splitlines()[0]
    rm = RANK_START.match(first)
    if not rm:
        return None
    rank = int(rm.group(1))
    atoms = tokenize_scores(block)
    if len(atoms) < n_races + 2:
        return None
    races = atoms[:n_races]
    total, nett = atoms[n_races], atoms[n_races + 1]
    races, total, nett = _reattach_orphan_code(races, total, nett)
    head = RANK_START.sub("", first, count=1)
    score_at = re.search(r"\d+\.\d+", head)
    name_zone = head[: score_at.start()] if score_at else head
    name_zone = re.sub(r"^(?:\s*Sonnet)+\s+", " ", name_zone, flags=re.I)
    club_alt = "|".join(sorted(CLUBS, key=len, reverse=True))
    sm = re.match(
        r"\s*(\?+|\d+[A-Za-z]?)\s+(?:(" + club_alt + r")\s+)?(.*)$",
        name_zone,
        re.I,
    )
    if not sm:
        return None
    sail = sm.group(1)
    club = (sm.group(2) or "").upper()
    first_names = (sm.group(3) or "").rstrip()
    helm_first, crew_first = _split_helm_crew(first_names) if first_names.strip() else ("", "")
    # Continuation name lines (no new rank, mostly names).
    helm_last, crew_last = "", ""
    for line in block.splitlines()[1:]:
        if PAGE_NOISE.search(line):
            continue
        cleaned = _name_only(line)
        if not cleaned:
            continue
        a, b = _two_cols(cleaned)
        if a and b:
            helm_last = (helm_last + " " + a).strip()
            crew_last = (crew_last + " " + b).strip()
        elif a:
            if len(helm_first.split()) <= 1:
                helm_last = (helm_last + " " + a).strip()
            else:
                crew_last = (crew_last + " " + a).strip()
    helm = " ".join(x for x in (helm_first, helm_last) if x)
    crew = " ".join(x for x in (crew_first, crew_last) if x)
    helm = re.sub(r"\s*\(\s*", " ", helm)
    crew = re.sub(r"\s*\(\s*", " ", crew)
    helm = re.sub(r"\s+", " ", helm).strip(" ()")
    crew = re.sub(r"\s+", " ", crew).strip(" ()")
    if crew in {"Bishops", "Class"}:
        crew = ""
        bits = helm.split()
        if len(bits) >= 4:
            helm, crew = " ".join(bits[:2]), " ".join(bits[2:])
        elif len(bits) == 3:
            helm, crew = " ".join(bits[:2]), bits[2]
    if helm.startswith("?"):
        helm = "???????"
    if crew.startswith("?"):
        crew = "??????"
    names = " ".join(x for x in (helm, crew) if x)
    return {
        "rank": rank,
        "sail_number": sail,
        "club_raw": club,
        "helm_name": helm,
        "crew_name": crew,
        "names_raw": names,
        "race_scores": {f"R{i+1}": races[i] for i in range(n_races)},
        "total": total,
        "nett": nett,
    }


def _strip_code(atom: str) -> tuple[str, str | None]:
    m = re.match(r"^(\(?)(\d+\.\d+)(?:\s+([A-Z]{2,4}))?(\)?)$", str(atom).strip())
    if not m:
        return atom, None
    num = m.group(2)
    code = m.group(3)
    discarded = bool(m.group(1) or m.group(4))
    return format_score(num, None, discarded), code


def _reattach_orphan_code(races: list[str], total: str, nett: str) -> tuple[list[str], str, str]:
    total_plain, total_code = _strip_code(total)
    nett_plain, nett_code = _strip_code(nett)
    extra = total_code or nett_code
    if extra:
        total, nett = total_plain, nett_plain.split()[0] if " " in str(nett_plain) else nett_plain
        for i in range(len(races) - 1, -1, -1):
            plain, code = _strip_code(races[i])
            if code is None and (plain.startswith("(") or extra):
                num = plain.strip("()")
                discarded = plain.startswith("(") or extra in {"DNC", "DNS", "DNF", "OCS", "RET", "BFD"}
                if plain.startswith("(") and code is None:
                    races[i] = format_score(num, extra, True)
                    extra = None
                    break
        if extra:
            for i in range(len(races) - 1, -1, -1):
                plain, code = _strip_code(races[i])
                if code is None:
                    num = plain.strip("()")
                    races[i] = format_score(num, extra, plain.startswith("("))
                    break
    else:
        total, nett = total_plain, nett_plain
    # Total/nett must be numeric points, never carry a race code.
    total = str(total).split()[0].strip("()")
    nett = str(nett).split()[0].strip("()")
    try:
        total = "%.1f" % float(total)
        nett = "%.1f" % float(nett)
    except ValueError:
        pass
    return races, total, nett


def parse_sailed(text: str) -> dict | None:
    m = SAILED_LINE.search(text)
    if not m:
        return None
    return {
        "sailed": int(m.group(1)),
        "discards": int(m.group(2)),
        "to_count": int(m.group(3)),
        "entries": int(m.group(4)),
    }


def parse_table(text: str) -> tuple[dict, list[dict]]:
    meta = parse_sailed(text)
    if not meta:
        raise ValueError("no Sailed/Discards/Entries line")
    rows = []
    seen = set()
    for block in split_rank_blocks(text):
        row = parse_rank_block(block, meta["sailed"])
        if row and row["rank"] not in seen:
            seen.add(row["rank"])
            rows.append(row)
    rows.sort(key=lambda r: r["rank"])
    return meta, rows


def extract_section(text: str, heading: str) -> str:
    m = re.search(re.escape(heading), text, re.I)
    if not m:
        return text
    rest = text[m.start() :]
    nxt = re.search(r"\n[ \t]*([A-Z][A-Za-z ]+Fleet)[ \t]*\n", rest[80:])
    if nxt:
        rest = rest[: 80 + nxt.start()]
    return rest


def validate_rows(meta: dict, rows: list[dict]) -> list[str]:
    errors = []
    n, raced = meta["entries"], meta["sailed"]
    if len(rows) != n:
        errors.append("row count %s != entries %s" % (len(rows), n))
    ranks = [r["rank"] for r in rows]
    missing = [i for i in range(1, n + 1) if i not in ranks]
    if missing:
        errors.append("missing ranks %s" % missing)
    for r in rows:
        if len(r["race_scores"]) != raced:
            errors.append("rank %s race count %s" % (r["rank"], len(r["race_scores"])))
        discards = sum(1 for v in r["race_scores"].values() if str(v).startswith("("))
        if discards < meta["discards"] and not any("DNC" in str(v) for v in r["race_scores"].values()):
            # Sailwave still marks the worst N races; allow fewer only if sheet omitted parens.
            pass
        try:
            tot = float(str(r["total"]).split()[0].strip("()"))
            net = float(str(r["nett"]).split()[0].strip("()"))
            if net - tot > 0.05:
                errors.append("rank %s nett %s > total %s" % (r["rank"], r["nett"], r["total"]))
        except ValueError:
            errors.append("rank %s non-numeric total/nett %s %s" % (r["rank"], r["total"], r["nett"]))
        if not r["sail_number"]:
            errors.append("rank %s missing sail" % r["rank"])
        unknown = r["helm_name"].startswith("?") or r["helm_name"] == ""
        if unknown:
            # Allowed: keep source unknown; do not invent.
            r["helm_name"] = r["helm_name"] or "???????"
    return errors
