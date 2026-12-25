"""Public /clubs/<region> slugs mapped from clubs.province plus WC sub-regions.

Subset pages (garden-route, west-coast) are name/address matches inside
Western Cape. They do not invent facts about clubs in other provinces.
"""
from __future__ import annotations

# slug -> public region name
CLUB_REGION_PAGES: tuple[tuple[str, str], ...] = (
    ("western-cape", "Western Cape"),
    ("gauteng", "Gauteng"),
    ("kwazulu-natal", "KwaZulu-Natal"),
    ("eastern-cape", "Eastern Cape"),
    ("garden-route", "Garden Route"),
    ("west-coast", "West Coast"),
    ("free-state", "Free State"),
    ("north-west", "North West"),
    ("mpumalanga", "Mpumalanga"),
    ("northern-cape", "Northern Cape"),
)

# clubs.province value (live /api/clubs) for province hubs
CLUB_REGION_PROVINCE = {
    "western-cape": "Western Cape",
    "gauteng": "Gauteng",
    "kwazulu-natal": "KwaZulu-Natal",
    "eastern-cape": "Eastern Cape",
    "free-state": "Free State",
    "north-west": "North West",
    "mpumalanga": "Mpumalanga",
    "northern-cape": "Northern Cape",
}

# Western Cape name/address tokens for the two coastal sub-region hubs
GARDEN_ROUTE_TOKENS = (
    "garden route",
    "knysna",
    "plettenberg",
    "george lakes",
    "mossel bay",
    "sedgefield",
    "wilderness",
)
WEST_COAST_TOKENS = (
    "langebaan",
    "saldanha",
    "mykonos",
    "port owen",
    "velddrif",
    "west coast",
)


def club_region_slugs() -> tuple[str, ...]:
    return tuple(slug for slug, _name in CLUB_REGION_PAGES)


def club_region_sitemap_paths() -> tuple[str, ...]:
    return tuple(f"/clubs/{slug}" for slug, _name in CLUB_REGION_PAGES)


def _norm_hay(parts: list[str]) -> str:
    return " ".join(parts).lower().replace("-", " ").replace("_", " ")


def club_matches_region(
    slug: str,
    *,
    province: str = "",
    fullname: str = "",
    abbrev: str = "",
    address: str = "",
    club_slug: str = "",
) -> bool:
    """True if this club belongs on /clubs/<slug>. No invented geography."""
    key = (slug or "").strip().lower()
    prov = (province or "").strip()
    if key in CLUB_REGION_PROVINCE:
        return prov.lower() == CLUB_REGION_PROVINCE[key].lower()
    hay = _norm_hay([fullname, abbrev, address, club_slug])
    if key == "garden-route":
        return prov.lower() == "western cape" and any(tok in hay for tok in GARDEN_ROUTE_TOKENS)
    if key == "west-coast":
        return prov.lower() == "western cape" and any(tok in hay for tok in WEST_COAST_TOKENS)
    return False
