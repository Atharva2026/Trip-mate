"""Overpass API lookups: opening hours and fees of a place, and nearby alternatives."""

from __future__ import annotations

import logging
import re

import requests

from services.core.http import USER_AGENT

logger = logging.getLogger("tripmate.overpass")

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Our categories -> OSM tag filters used to find alternatives.
CATEGORY_TAGS = {
    "temple": ['"amenity"="place_of_worship"'],
    "museum": ['"tourism"="museum"'],
    "fort": ['"historic"="fort"', '"historic"="castle"'],
    "beach": ['"natural"="beach"'],
    "viewpoint": ['"tourism"="viewpoint"'],
    "meal": ['"amenity"="restaurant"', '"amenity"="cafe"'],
    "cafe": ['"amenity"="cafe"'],
    "sight": ['"tourism"="attraction"'],
    "monument": ['"historic"="monument"', '"historic"="memorial"'],
    "park": ['"leisure"="park"'],
    "falls": ['"waterway"="waterfall"'],
}


def _query(q: str, timeout: float = 12.0) -> list[dict]:
    try:
        r = requests.post(OVERPASS_URL, data={"data": q}, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        r.raise_for_status()
        return r.json().get("elements", [])
    except Exception as e:  # noqa: BLE001
        logger.warning("overpass failed: %s", e)
        return []


def _fee(tags: dict) -> float | None:
    if tags.get("fee") == "no":
        return 0.0
    m = re.search(r"(\d+)", tags.get("charge", ""))
    return float(m.group(1)) if m else None


def place_details(osm_id: str) -> dict | None:
    """Tags of one OSM object, e.g. "node/123" -> {"opening_hours": ..., "entry_fee": ...}."""
    if not osm_id or "/" not in osm_id:
        return None
    kind, num = osm_id.split("/", 1)
    kind = {"N": "node", "W": "way", "R": "relation"}.get(kind, kind)
    els = _query(f"[out:json][timeout:10];{kind}({num});out tags;")
    if not els:
        return None
    tags = els[0].get("tags", {})
    return {"opening_hours": tags.get("opening_hours"), "entry_fee": _fee(tags), "website": tags.get("website")}


def alternatives_near(lat: float, lon: float, category: str, radius_m: int = 6000, limit: int = 8) -> list[dict]:
    filters = CATEGORY_TAGS.get(category)
    if not filters:
        return []
    parts = "".join(f"nwr[{f}](around:{radius_m},{lat},{lon});" for f in filters)
    els = _query(f"[out:json][timeout:12];({parts});out center tags {limit * 3};")
    out = []
    for el in els:
        tags = el.get("tags", {})
        name = tags.get("name:en") or tags.get("name")
        la = el.get("lat") or (el.get("center") or {}).get("lat")
        lo = el.get("lon") or (el.get("center") or {}).get("lon")
        if not name or la is None:
            continue
        out.append({"name": name, "lat": la, "lon": lo, "opening_hours": tags.get("opening_hours"),
                    "entry_fee": _fee(tags), "osm_id": f"{el['type']}/{el['id']}"})
        if len(out) >= limit:
            break
    return out
