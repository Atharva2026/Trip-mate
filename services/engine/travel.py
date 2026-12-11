"""Travel-time physics: routing time x road factor + mode buffer.

Routing time comes from the world snapshot (OSRM, fetched by the resolver).
When a route is missing the engine falls back to a straight-line estimate and
says so in the evidence, so a guess is never presented as a measurement.
"""

from __future__ import annotations

import datetime as dt
import math

from .models import Evidence, Leg, Place, RouteInfo, World, route_key

# Multipliers on routing time. Tuned from typical Western Ghats and Himalayan
# drives; the curated layer or world snapshot may override them per trip.
ROAD_FACTORS: dict[str, float] = {
    "highway": 1.05,
    "city": 1.15,
    "village": 1.2,
    "ghat": 1.6,
    "hill": 1.8,
}
PEAK_CITY_FACTOR = 1.3  # 8-10 am and 5-8 pm in city traffic

# Minutes added per leg: finding the cab, waiting at the stand, parking.
MODE_BUFFER: dict[str, int] = {
    "walk": 0,
    "cab": 10,
    "car": 5,
    "bike": 5,
    "bus": 20,
    "train": 15,
    "ferry": 15,
    "flight": 90,
}

# Straight-line fallback: average door-to-door speed (km/h) and detour factor.
FALLBACK_SPEED = {"walk": 4.5, "cab": 40, "car": 40, "bike": 35, "bus": 30, "train": 50, "ferry": 18, "flight": 600}
DETOUR = {"walk": 1.25, "cab": 1.35, "car": 1.35, "bike": 1.35, "bus": 1.4, "train": 1.3, "ferry": 1.2, "flight": 1.05}
MODE_LABEL = {"walk": "walk", "cab": "cab", "car": "car", "bike": "scooter", "bus": "bus", "train": "train", "ferry": "ferry", "flight": "flight"}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def fallback_route(a: Place, b: Place, mode: str) -> RouteInfo:
    if a.lat is None or b.lat is None or a.lon is None or b.lon is None:
        return RouteInfo(minutes=30.0, km=0.0, source="default 30 min (no coordinates)")
    km = haversine_km(a.lat, a.lon, b.lat, b.lon) * DETOUR.get(mode, 1.35)
    minutes = km / FALLBACK_SPEED.get(mode, 40) * 60
    return RouteInfo(
        minutes=round(minutes, 1),
        km=round(km, 2),
        geometry=[[a.lon, a.lat], [b.lon, b.lat]],
        source="straight-line estimate",
    )


ROAD_MODES = ("cab", "car", "bike", "bus")


def bucket(leg: Leg, dest: Place) -> str | None:
    """Which learned multiplier a leg uses: its road type, "local" for an unmarked road, or "walk"."""
    if leg.mode == "walk":
        return "walk"
    if leg.mode in ROAD_MODES:
        return leg.road_type or dest.road_type or "local"
    return None


def road_factor(leg: Leg, dest: Place, world: World, depart: dt.datetime) -> tuple[float, str]:
    road = leg.road_type or dest.road_type
    key = bucket(leg, dest)
    learned = world.learned.get(key) if key and key not in world.road_factors else None
    factors = {**ROAD_FACTORS, **{k: v.factor for k, v in world.learned.items()}, **world.road_factors}
    f, why = 1.0, ""
    if leg.mode in ROAD_MODES and (road or learned):
        f = factors.get(key, 1.0)
        why = f"{road} road x{f:g}" if road else f"local roads x{f:g}"
    elif leg.mode == "walk" and learned:
        f = learned.factor
        why = f"walking x{f:g}"
    if learned:
        why += f" (measured on {learned.trips} real trip{'s' if learned.trips != 1 else ''})"
    if leg.mode in ("cab", "car", "bike", "bus") and road == "city" and (8 <= depart.hour < 10 or 17 <= depart.hour < 20):
        f *= PEAK_CITY_FACTOR
        why = f"city peak hours x{f:.2f}"
    return f, why


def leg_time(a: Place, b: Place, leg: Leg, world: World, depart: dt.datetime) -> tuple[float, RouteInfo, list[Evidence]]:
    """Total minutes for a leg (routing x factor + buffer), the route and its evidence."""
    key = route_key(a, b, leg.mode)
    route = world.routes.get(key) or fallback_route(a, b, leg.mode)
    factor, why = road_factor(leg, b, world, depart)
    buffer = MODE_BUFFER.get(leg.mode, 10)
    total = route.minutes * factor + buffer
    label = f"{MODE_LABEL.get(leg.mode, leg.mode).capitalize()} {route.km:.0f} km: {route.minutes:.0f} min routing"
    if why:
        label += f", {why}"
    if buffer:
        label += f", +{buffer} min buffer"
    label += f" = {fmt_minutes(total)}"
    ev = [Evidence(kind="route", label=label, source=route.source, fetched_at=route.fetched_at)]
    return total, route, ev


def fmt_minutes(m: float) -> str:
    m = int(round(m))
    if m < 60:
        return f"{m} min"
    h, mi = divmod(m, 60)
    return f"{h} h" if mi == 0 else f"{h} h {mi} min"
