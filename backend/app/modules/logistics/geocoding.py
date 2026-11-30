"""Location geocoding with in-memory caching, Nominatim lookup, and local fallback."""

import logging

import httpx

logger = logging.getLogger(__name__)

_DEFAULT_COORDS: tuple[float, float] = (16.42, 80.45)

_KNOWN_LOCATION_COORDS: tuple[tuple[str, tuple[float, float]], ...] = (
    # Andhra Pradesh
    ("chittoor", (13.2172, 79.1003)),
    ("tirupati", (13.6288, 79.4192)),
    ("madanapalle", (13.5503, 78.5029)),
    ("palamaneru", (13.2000, 78.7500)),
    ("punganur", (13.3667, 78.5833)),
    ("srikalahasti", (13.7498, 79.7037)),
    ("puttur", (13.4419, 79.5531)),
    ("nagari", (13.3333, 79.5833)),
    ("tadikonda", (16.42, 80.45)),
    ("tenali", (16.2428, 80.64)),
    ("mangalagiri", (16.4307, 80.5680)),
    ("guntur", (16.3067, 80.4365)),
    ("narasaraopet", (16.2348, 80.0493)),
    ("bapatla", (15.9044, 80.4675)),
    ("vijayawada", (16.5062, 80.648)),
    ("machilipatnam", (16.1875, 81.1389)),
    ("gudivada", (16.4345, 80.9931)),
    ("nuzvid", (16.7881, 80.8466)),
    ("krishna", (16.5, 80.75)),
    ("eluru", (16.7107, 81.0952)),
    ("bhimavaram", (16.5449, 81.5212)),
    ("tadepalligudem", (16.8147, 81.5271)),
    ("rajahmundry", (17.0005, 81.804)),
    ("kakinada", (16.9891, 82.2475)),
    ("amalapuram", (16.5787, 82.0061)),
    ("visakhapatnam", (17.6868, 83.2185)),
    ("anakapalle", (17.6913, 83.0039)),
    ("vizianagaram", (18.1067, 83.3956)),
    ("srikakulam", (18.2949, 83.8938)),
    ("ongole", (15.5057, 80.0499)),
    ("markapur", (15.7356, 79.2704)),
    ("prakasam", (15.5057, 80.0499)),
    ("nellore", (14.4426, 79.9865)),
    ("kavali", (14.9132, 79.9944)),
    ("gudur", (14.1487, 79.8504)),
    ("kadapa", (14.4673, 78.8242)),
    ("proddatur", (14.7502, 78.5481)),
    ("rajampet", (14.1955, 79.1583)),
    ("anantapur", (14.6819, 77.6006)),
    ("hindupur", (13.8281, 77.4914)),
    ("tadpatri", (14.9091, 78.0092)),
    ("kurnool", (15.8281, 78.0373)),
    ("nandyal", (15.4777, 78.4836)),
    ("adoni", (15.6279, 77.2750)),
    # Telangana
    ("hyderabad", (17.385, 78.4867)),
    ("rangareddy", (17.3000, 78.4000)),
    ("medchal", (17.6297, 78.4814)),
    ("sangareddy", (17.6194, 78.0819)),
    ("nalgonda", (17.0575, 79.2690)),
    ("suryapet", (17.1314, 79.6336)),
    ("khammam", (17.2473, 80.1514)),
    ("warangal", (17.9689, 79.5941)),
    ("karimnagar", (18.4386, 79.1288)),
    ("nizamabad", (18.6725, 78.0941)),
    ("adilabad", (19.6641, 78.5320)),
    ("mahabubnagar", (16.7488, 78.0035)),
    # Neighboring Hubs
    ("chennai", (13.0827, 80.2707)),
    ("vellore", (12.9165, 79.1325)),
    ("bengaluru", (12.9716, 77.5946)),
    ("bangalore", (12.9716, 77.5946)),
    ("kolar", (13.1362, 78.1291)),
)

_GEOCODE_CACHE: dict[str, tuple[float, float]] = {}


def infer_coords_from_label(label: str) -> tuple[float, float]:
    """Resolve approximate coordinates from known local place names."""
    lowered = label.lower().strip()
    for keyword, coords in _KNOWN_LOCATION_COORDS:
        if keyword in lowered:
            return coords
    return _DEFAULT_COORDS


def is_legacy_default_coords(
    latitude: float | None,
    longitude: float | None,
    label: str,
) -> bool:
    """Detect legacy hardcoded Tadikonda/Guntur fallback coordinates on non-Guntur labels."""
    if latitude is None or longitude is None:
        return False
    lowered = label.lower()
    if "tadikonda" in lowered or "guntur" in lowered:
        return False
    return (
        abs(latitude - _DEFAULT_COORDS[0]) < 0.001
        and abs(longitude - _DEFAULT_COORDS[1]) < 0.001
    )


async def _query_nominatim(query: str) -> tuple[float, float] | None:
    try:
        async with httpx.AsyncClient(
            timeout=2.0,
            headers={"User-Agent": "PolamRaksha/1.0 (agricultural-surplus-marketplace)"},
        ) as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": f"{query}, India", "format": "json", "limit": "1"},
            )
            resp.raise_for_status()
            results = resp.json()
            if isinstance(results, list) and results:
                first = results[0]
                return (float(first["lat"]), float(first["lon"]))
    except Exception as exc:
        logger.debug("Nominatim geocoding fallback for %r: %s", query, exc)
    return None


async def resolve_location_coordinates(
    label: str,
    *,
    allow_network: bool = True,
) -> tuple[float, float]:
    """Resolve coordinates for any location label using cache, Nominatim, and local fallback."""
    normalized = " ".join(label.strip().lower().split())
    if not normalized:
        return _DEFAULT_COORDS

    if normalized in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[normalized]

    if allow_network:
        # Try full label first, then progressively broader comma-separated segments
        parts = [p.strip() for p in label.split(",") if p.strip()]
        candidates = [label.strip()]
        if len(parts) > 1:
            candidates.extend(parts[1:])
        for candidate in candidates:
            coords = await _query_nominatim(candidate)
            if coords is not None:
                _GEOCODE_CACHE[normalized] = coords
                return coords

    fallback = infer_coords_from_label(label)
    _GEOCODE_CACHE[normalized] = fallback
    return fallback
