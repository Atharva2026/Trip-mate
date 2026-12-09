"""Geocoding with Nominatim (primary) and Photon (fallback), at most 1 request/s.

Both are OpenStreetMap services with fair-use policies: we send a generic
User-Agent and never more than one request per second.
"""

from __future__ import annotations

import logging
import threading
import time

import requests

from services.core.http import USER_AGENT

logger = logging.getLogger("tripmate.geocode")

NOMINATIM = "https://nominatim.openstreetmap.org/search"
PHOTON = "https://photon.komoot.io/api/"
_lock = threading.Lock()
_last = 0.0


def _throttle() -> None:
    global _last
    with _lock:
        wait = 1.05 - (time.monotonic() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()


def geocode(query: str, near: tuple[float, float] | None = None, timeout: float = 6.0) -> dict | None:
    """Return {"name", "lat", "lon", "osm_id", "source"} or None."""
    if not query.strip():
        return None
    params = {"q": query, "format": "json", "limit": 1, "countrycodes": "in"}
    if near:
        lat, lon = near
        params["viewbox"] = f"{lon - 0.4},{lat + 0.4},{lon + 0.4},{lat - 0.4}"
    try:
        _throttle()
        r = requests.get(NOMINATIM, params=params, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        r.raise_for_status()
        data = r.json()
        if data:
            it = data[0]
            osm = f"{it.get('osm_type', 'node')}/{it.get('osm_id')}" if it.get("osm_id") else None
            return {"name": it.get("display_name", query).split(",")[0], "lat": float(it["lat"]), "lon": float(it["lon"]),
                    "osm_id": osm, "source": "OpenStreetMap Nominatim"}
    except Exception as e:  # noqa: BLE001
        logger.warning("nominatim failed for %r: %s", query, e)
    try:
        _throttle()
        p = {"q": query, "limit": 1}
        if near:
            p["lat"], p["lon"] = near
        r = requests.get(PHOTON, params=p, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        r.raise_for_status()
        feats = r.json().get("features") or []
        if feats:
            f = feats[0]
            lon, lat = f["geometry"]["coordinates"]
            props = f.get("properties", {})
            osm = f"{props.get('osm_type', 'N')}/{props.get('osm_id')}" if props.get("osm_id") else None
            return {"name": props.get("name", query), "lat": float(lat), "lon": float(lon), "osm_id": osm, "source": "Photon (OpenStreetMap)"}
    except Exception as e:  # noqa: BLE001
        logger.warning("photon failed for %r: %s", query, e)
    return None
