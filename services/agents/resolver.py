"""Resolver agent: give every stop a real place, then snapshot the world.

Order of sources for a place: curated layer -> Nominatim/Photon -> Overpass tags
(opening hours, fee). Then OSRM routes for every road leg and Open-Meteo
weather per day. Every fact keeps its source and fetch time. With
TRIPMATE_OFFLINE=1 nothing touches the network: unresolved stops stay
unresolved (the engine reports them as unverified) and legs use the labelled
straight-line estimate.
"""

from __future__ import annotations

import datetime as dt
import logging
import os
import re
import time
from typing import Any, Callable

from services.engine.models import HOURS_MATTER, Alternative, Evidence, Place, Plan, RouteInfo, World, now_iso, route_key
from services.engine.travel import haversine_km
from services.tools import curated

logger = logging.getLogger("tripmate.resolver")

Emit = Callable[[dict], None]
STAY_WORDS = re.compile(r"\b(homestay|home stay|hotel|hostel|guest ?house|resort|villa|airbnb|camp|stay|room|check[- ]?in)\b", re.I)
ROAD_MODES = ("cab", "car", "bike", "bus")
_place_cache: dict[str, dict | None] = {}


def offline() -> bool:
    return os.getenv("TRIPMATE_OFFLINE", "0") == "1"


def _noop(_: dict) -> None:
    pass


def _geocode(query: str, near: tuple[float, float] | None) -> dict | None:
    if offline():
        return None
    key = f"{query.lower()}|{near}"
    if key not in _place_cache:
        from services.tools.geocode import geocode

        _place_cache[key] = geocode(query, near=near)
    return _place_cache[key]


def _details(osm_id: str | None) -> dict | None:
    if offline() or not osm_id:
        return None
    key = f"osm:{osm_id}"
    if key not in _place_cache:
        from services.tools.overpass import place_details

        _place_cache[key] = place_details(osm_id)
    return _place_cache[key]


def _near(p: Place, lat: float, lon: float, label: str) -> Place:
    return Place(name=p.name, lat=lat, lon=lon, resolved=True,
                 facts=[Evidence(kind="location", label=label, source="TripMate resolver (approximate)")])


def resolve_places(plan: Plan, dest: dict | None, emit: Emit = _noop) -> Plan:
    plan = plan.model_copy(deep=True)
    center = tuple(dest["center"]) if dest else None
    dest_name = dest["name"] if dest else plan.destination
    stays: dict[int, Place | None] = {}
    for day in plan.days:
        # Where the group sleeps tonight (and wakes up tomorrow).
        stay_place = None
        if day.note:
            cp = curated.match_place(day.note, dest)
            if cp:
                stay_place = _near(Place(name=day.note), cp["lat"], cp["lon"], f"{day.note}: near {cp['name']} (approximate)")
            else:
                g = _geocode(f"{day.note}, {dest_name}", center)
                if g:
                    stay_place = _near(Place(name=day.note), g["lat"], g["lon"], f"{day.note} ({g['source']})")
        if stay_place is None and day.index > 0:
            stay_place = stays.get(day.index - 1)
        stays[day.index] = stay_place

        prev_place: Place | None = None
        for stop in day.stops:
            emit({"type": "resolve", "stop_id": stop.id, "name": stop.name})
            q = stop.place.name or stop.name
            kept = [f for f in stop.place.facts if f.kind == "booking"]
            cp = curated.match_place(stop.name, dest) or curated.match_place(q, dest)
            if stop.category == "meal" and STAY_WORDS.search(stop.name) and stay_place:
                stop.place = stay_place.model_copy(deep=True)
                stop.place.name = stop.name
            elif cp and stop.category == "meal" and cp["category"] != "meal":
                stop.place = _near(stop.place, cp["lat"], cp["lon"], f"{stop.name}: near {cp['name']} (approximate)")
            elif cp:
                stop.place = curated.place_from_curated(cp, fetched_at=now_iso())
                if not stop.flags.sun and stop.category not in ("transit", "meal", "event"):
                    stop.name = cp["name"]
                if stop.category in ("sight", "beach") and cp["category"] not in ("meal",):
                    stop.category = cp["category"] if stop.category == "sight" else stop.category
                if stop.cost_pp is None and cp.get("entry_fee") is not None:
                    stop.cost_pp = float(cp["entry_fee"])
                if cp.get("booking"):
                    stop.flags.booking_needed = True
                if cp.get("outdoor"):
                    stop.flags.outdoor = True
            elif STAY_WORDS.search(stop.name) and stay_place:
                stop.place = stay_place.model_copy(deep=True)
                stop.place.name = stop.name
            else:
                g = _geocode(f"{q}, {dest_name}" if dest_name and dest_name.lower() not in q.lower() else q, center)
                if g and (center is None or haversine_km(g["lat"], g["lon"], *center) < 150):
                    facts = [Evidence(kind="location", label=f"{g['name']} ({g['lat']:.4f}, {g['lon']:.4f})", source=g["source"], fetched_at=now_iso())]
                    place = Place(name=q, lat=g["lat"], lon=g["lon"], osm_id=g.get("osm_id"), resolved=True, facts=facts)
                    if stop.category in HOURS_MATTER or stop.cost_pp is None:
                        d = _details(g.get("osm_id"))
                        if d and d.get("opening_hours"):
                            place.opening_hours = d["opening_hours"]
                            facts.append(Evidence(kind="opening_hours", label=d["opening_hours"], source="OpenStreetMap", fetched_at=now_iso()))
                        if d and d.get("entry_fee") is not None:
                            place.entry_fee = d["entry_fee"]
                            facts.append(Evidence(kind="price", label=f"Entry ₹{d['entry_fee']:.0f}", source="OpenStreetMap", fetched_at=now_iso()))
                            if stop.cost_pp is None:
                                stop.cost_pp = d["entry_fee"]
                    stop.place = place
                elif stop.category == "meal" and prev_place and prev_place.lat is not None:
                    stop.place = _near(stop.place, prev_place.lat, prev_place.lon, f"{stop.name}: assumed near {prev_place.name}")
            stop.place.facts.extend(f for f in kept if f not in stop.place.facts)
            if stop.category == "meal" and stop.cost_pp is None and dest:
                stop.cost_pp = float(dest.get("typical", {}).get("meal", 0)) or None
            prev_place = stop.place if stop.place.lat is not None else prev_place
        # Untold modes: short hops are walks.
        for i, leg in enumerate(day.legs):
            a, b = day.stops[i].place, day.stops[i + 1].place
            if leg.source_ref is None and leg.mode == "cab" and a.lat is not None and b.lat is not None:
                if haversine_km(a.lat, a.lon, b.lat, b.lon) < 1.2:
                    leg.mode = "walk"
    return plan


TABLE_SOURCE = "OSRM table"
MAX_TABLE_POINTS = 60


def add_pair_routes(plan: Plan, world: World) -> int:
    """Real driving times between every pair of the plan's stops, in one OSRM table request.

    Fixes reorder stops and move them between days, which creates legs the plan never had.
    Without this they would be scored on straight-line estimates, then fall apart once the
    plan is re-routed. Legs the plan already has are left alone so its current score holds.
    Returns how many routes were added (0 when offline or the request fails)."""
    if offline():
        return 0
    current = {route_key(d.stops[i].place, d.stops[i + 1].place, "cab") for d in plan.days for i in range(len(d.stops) - 1)}
    places: dict[str, Any] = {}
    for d in plan.days:
        for s in d.stops:
            if s.place.lat is not None and s.place.lon is not None:
                places.setdefault(f"{s.place.lat:.4f},{s.place.lon:.4f}", s.place)
    pts = list(places.values())[:MAX_TABLE_POINTS]
    missing = [(i, j) for i, a in enumerate(pts) for j, b in enumerate(pts)
               if i != j and (k := route_key(a, b, "cab")) not in world.routes and k not in current]
    if len(pts) < 2 or not missing:
        return 0
    try:
        from services.tools.osrm import table_full

        mins, kms = table_full([(p.lat, p.lon) for p in pts])
    except Exception as e:  # noqa: BLE001
        logger.info("route table failed: %s", e)
        return 0
    added, at = 0, now_iso()
    for i, j in missing:
        if mins[i][j] is None:
            continue
        a, b = pts[i], pts[j]
        world.routes[route_key(a, b, "cab")] = RouteInfo(
            minutes=mins[i][j], km=kms[i][j] or 0.0, geometry=[[a.lon, a.lat], [b.lon, b.lat]],
            source=TABLE_SOURCE, fetched_at=at)
        added += 1
    return added


def upgrade_table_routes(plan: Plan, world: World) -> int:
    """Swap table-only routes on the plan's actual legs for full routes, so the map draws the road."""
    if offline():
        return 0
    from services.tools.osrm import PUBLIC_DEMO, osrm_base, route

    done = 0
    for d in plan.days:
        for i, leg in enumerate(d.legs):
            a, b = d.stops[i].place, d.stops[i + 1].place
            key = route_key(a, b, leg.mode)
            r = world.routes.get(key)
            if not r or r.source != TABLE_SOURCE or leg.mode not in ROAD_MODES:
                continue
            try:
                world.routes[key] = route((a.lat, a.lon), (b.lat, b.lon), "driving")
                done += 1
                if osrm_base() == PUBLIC_DEMO:
                    time.sleep(1.0)
            except Exception as e:  # noqa: BLE001
                logger.info("route %s -> %s failed: %s", a.name, b.name, e)
    return done


def snapshot_world(plan: Plan, dest: dict | None, old: World | None = None, emit: Emit = _noop) -> World:
    from services.tools.osrm import PUBLIC_DEMO, osrm_base

    from services.agents import learning

    world = World(snapshot_at=now_iso(), learned=learning.current())
    public = osrm_base() == PUBLIC_DEMO
    for day in plan.days:
        for i, leg in enumerate(day.legs):
            a, b = day.stops[i].place, day.stops[i + 1].place
            if a.lat is None or b.lat is None or leg.mode not in (*ROAD_MODES, "walk"):
                continue
            key = route_key(a, b, leg.mode)
            if old and key in old.routes:
                world.routes[key] = old.routes[key]
                continue
            if offline() or key in world.routes:
                continue
            if leg.mode == "walk" and (public or haversine_km(a.lat, a.lon, b.lat, b.lon) < 3):
                continue  # short walks: the straight-line estimate is good enough
            emit({"type": "route", "from": a.name, "to": b.name})
            try:
                from services.tools.osrm import route

                world.routes[key] = route((a.lat, a.lon), (b.lat, b.lon), "foot" if leg.mode == "walk" else "driving")
                if public:
                    time.sleep(1.0)  # the public demo allows about one request per second
            except Exception as e:  # noqa: BLE001
                logger.info("route %s -> %s failed: %s", a.name, b.name, e)
        pts = [(s.place.lat, s.place.lon) for s in day.stops if s.place.lat is not None]
        if pts and not offline():
            lat, lon = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            prior = [w for w in (old.weather if old else []) if any(h.startswith(day.date.isoformat()) for h in w.hours)
                     and haversine_km(w.lat, w.lon, lat, lon) < 30]
            if prior:
                world.weather.append(prior[0])
            elif day.date <= dt.date.today() + dt.timedelta(days=15):
                emit({"type": "weather", "day_index": day.index})
                try:
                    from services.tools.weather import hourly_forecast

                    world.weather.append(hourly_forecast(lat, lon, day.date, day.date))
                except Exception as e:  # noqa: BLE001
                    logger.info("weather failed: %s", e)
        elif old:
            world.weather.extend(w for w in old.weather if any(h.startswith(day.date.isoformat()) for h in w.hours))
    world.alternatives = curated_alternatives(plan, dest) + (list(old.alternatives) if old else [])
    # Keep the stop-to-stop table from earlier snapshots, then fill any gaps in one request.
    for key, r in (old.routes.items() if old else []):
        if r.source == TABLE_SOURCE and key not in world.routes:
            world.routes[key] = r
    add_pair_routes(plan, world)
    return world


def curated_alternatives(plan: Plan, dest: dict | None) -> list[Alternative]:
    """Nearby curated places of the same kind, as swap candidates for the repair loop."""
    if not dest:
        return []
    used = {s.place.name for d in plan.days for s in d.stops}
    out = []
    for d in plan.days:
        for s in d.stops:
            if s.category not in HOURS_MATTER and s.category not in ("beach", "trek", "viewpoint"):
                continue
            if s.place.lat is None:
                continue
            for p in dest.get("places", []):
                if p["name"] in used or p["category"] != s.category:
                    continue
                if haversine_km(s.place.lat, s.place.lon, p["lat"], p["lon"]) <= 25:
                    out.append(Alternative(for_stop=s.id, name=p["name"], category=p["category"], lat=p["lat"], lon=p["lon"],
                                           opening_hours=p.get("opening_hours"), entry_fee=p.get("entry_fee"), source=curated.SOURCE))
    return out


def overpass_alternatives(plan: Plan, stop_ids: list[str]) -> list[Alternative]:
    """Open alternatives from OpenStreetMap near stops that failed (called by the repair agent)."""
    if offline():
        return []
    from services.tools.overpass import alternatives_near

    out = []
    for sid in stop_ids[:3]:
        found = plan.find_stop(sid)
        if not found:
            continue
        day, i = found
        s = day.stops[i]
        if s.place.lat is None:
            continue
        for a in alternatives_near(s.place.lat, s.place.lon, s.category):
            if a["name"] != s.place.name:
                out.append(Alternative(for_stop=sid, name=a["name"], category=s.category, lat=a["lat"], lon=a["lon"],
                                       opening_hours=a.get("opening_hours"), entry_fee=a.get("entry_fee"), source="OpenStreetMap"))
    return out
