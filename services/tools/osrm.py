"""Road routing through OSRM.

Use a self-hosted OSRM (``OSRM_URL``, see infra/osrm) for anything beyond light
use: the public demo server's policy forbids heavy traffic. Results are cached.
"""

from __future__ import annotations

import logging
import os

import requests

from services.core.http import USER_AGENT
from services.engine.models import RouteInfo, now_iso

logger = logging.getLogger("tripmate.osrm")

PUBLIC_DEMO = "https://router.project-osrm.org"
PROFILES = {"road": "driving", "foot": "foot"}


def osrm_base() -> str:
    return os.getenv("OSRM_URL", PUBLIC_DEMO).rstrip("/")


_routes: dict[tuple, RouteInfo] = {}
_ROUTES_MAX = 4000


def route(a: tuple[float, float], b: tuple[float, float], profile: str = "driving") -> RouteInfo:
    """Route between (lat, lon) points. Raises on failure so safe_tool_call can fall back."""
    key = (round(a[0], 5), round(a[1], 5), round(b[0], 5), round(b[1], 5), profile, osrm_base())
    if key in _routes:
        return _routes[key].model_copy(deep=True)
    info = _fetch_route(a, b, profile)
    if len(_routes) >= _ROUTES_MAX:
        _routes.clear()
    _routes[key] = info
    return info.model_copy(deep=True)


def _fetch_route(a: tuple[float, float], b: tuple[float, float], profile: str) -> RouteInfo:
    base = osrm_base()
    # The public demo server only serves the driving profile.
    if base == PUBLIC_DEMO and profile != "driving":
        raise RuntimeError("public OSRM demo only supports driving")
    url = f"{base}/route/v1/{profile}/{a[1]},{a[0]};{b[1]},{b[0]}"
    res = requests.get(
        url,
        params={"overview": "simplified", "geometries": "geojson"},
        headers={"User-Agent": USER_AGENT},
        timeout=8,
    )
    res.raise_for_status()
    data = res.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RuntimeError(f"OSRM: {data.get('code')}")
    r = data["routes"][0]
    coords = r["geometry"]["coordinates"]
    # Keep at most ~60 vertices: enough for a smooth animated line.
    step = max(1, len(coords) // 60)
    geom = coords[::step]
    if geom[-1] != coords[-1]:
        geom.append(coords[-1])
    return RouteInfo(
        minutes=round(r["duration"] / 60, 1),
        km=round(r["distance"] / 1000, 2),
        geometry=[[round(x, 6), round(y, 6)] for x, y in geom],
        source="OSRM" if base != PUBLIC_DEMO else "OSRM (public demo)",
        fetched_at=now_iso(),
    )


def table_full(points: list[tuple[float, float]], profile: str = "driving") -> tuple[list[list[float | None]], list[list[float | None]]]:
    """Duration (minutes) and distance (km) matrices between (lat, lon) points, in one request."""
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    res = requests.get(
        f"{osrm_base()}/table/v1/{profile}/{coords}",
        params={"annotations": "duration,distance"},
        headers={"User-Agent": USER_AGENT},
        timeout=15,
    )
    res.raise_for_status()
    data = res.json()
    if data.get("code") != "Ok":
        raise RuntimeError(f"OSRM table: {data.get('code')}")
    mins = [[None if d is None else round(d / 60, 1) for d in row] for row in data["durations"]]
    kms = [[None if d is None else round(d / 1000, 2) for d in row] for row in data["distances"]]
    return mins, kms


def table(points: list[tuple[float, float]], profile: str = "driving") -> list[list[float | None]]:
    """Duration matrix in minutes between (lat, lon) points."""
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    res = requests.get(
        f"{osrm_base()}/table/v1/{profile}/{coords}",
        params={"annotations": "duration"},
        headers={"User-Agent": USER_AGENT},
        timeout=10,
    )
    res.raise_for_status()
    data = res.json()
    return [[None if d is None else round(d / 60, 1) for d in row] for row in data["durations"]]
