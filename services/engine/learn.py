"""Learn from real trips: compare Live mode check-ins with the rehearsal, and turn
measured travel times into road multipliers for future rehearsals.

A check-in only says "we were here at this time". Leg times are inferred from
two check-ins at consecutive stops, less the time the rehearsal expected you to
spend at the first one. That is an estimate, so odd values are dropped and the
learned factor is pulled towards the engine's own default until there are
enough trips behind it.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict

from .models import LearnedFactor, Plan, RehearsalResult, World, route_key
from .travel import MODE_BUFFER, ROAD_FACTORS, bucket, fallback_route, haversine_km

NEAR_KM = 0.35  # a check-in this close to a stop counts as being at it
MIN_ROUTING_MIN = 5.0  # shorter legs are too noisy to learn from
FACTOR_RANGE = (0.5, 4.0)
MIN_LEGS = 3  # observations needed before a bucket changes anything
PRIOR_WEIGHT = 4  # how many legs' worth of trust the built-in default keeps


def _planned(day_date: dt.date, hhmm: str | None) -> dt.datetime | None:
    if not hhmm:
        return None
    h, m = (int(x) for x in hhmm.split(":"))
    return dt.datetime.combine(day_date, dt.time(h, m))


def match_checkins(plan: Plan, res: RehearsalResult, checkins: list[dict]) -> dict[str, dt.datetime]:
    """Stop id -> the first check-in time at that stop (within NEAR_KM, on that stop's day)."""
    by_date: dict[dt.date, list] = defaultdict(list)
    for c in checkins:
        at = c["at"] if isinstance(c["at"], dt.datetime) else dt.datetime.fromisoformat(c["at"])
        by_date[at.date()].append((at.replace(tzinfo=None), c["lat"], c["lon"]))
    timing = {s.stop_id: s for s in res.stops}
    found: dict[str, dt.datetime] = {}
    for d in plan.days:
        for at, lat, lon in sorted(by_date.get(d.date, [])):
            # Several stops can share a place (breakfast, lunch, dinner at one cafe): of the
            # unvisited ones nearby, take the one the rehearsal expected closest to this time.
            near = [s for s in d.stops if s.id not in found and s.id in timing and s.place.lat is not None
                    and s.place.lon is not None and haversine_km(lat, lon, s.place.lat, s.place.lon) <= NEAR_KM]
            if near:
                best = min(near, key=lambda s: abs((timing[s.id].arrive - at).total_seconds()))
                found[best.id] = at
    return found


def review(plan: Plan, world: World, res: RehearsalResult, checkins: list[dict]) -> dict:
    """Planned vs rehearsed vs what really happened, stop by stop, and the leg times it implies."""
    seen = match_checkins(plan, res, checkins)
    timing = {s.stop_id: s for s in res.stops}
    stops, legs = [], []
    for d in plan.days:
        for k, s in enumerate(d.stops):
            t = timing.get(s.id)
            if s.id in seen and t:
                planned = _planned(d.date, s.planned_start)
                actual = seen[s.id]
                stops.append({
                    "stop_id": s.id, "name": s.name, "day_index": d.index,
                    "planned": planned.isoformat() if planned else None,
                    "rehearsed": t.arrive.isoformat(), "actual": actual.isoformat(),
                    "vs_plan_min": round((actual - planned).total_seconds() / 60) if planned else None,
                    "vs_rehearsal_min": round((actual - t.arrive).total_seconds() / 60),
                })
            if k + 1 >= len(d.stops):
                continue
            a, b, leg = s, d.stops[k + 1], d.leg(k)
            key = bucket(leg, b.place)
            ta, tb = timing.get(a.id), timing.get(b.id)
            if key is None or leg.fixed_departure or leg.departures or a.id not in seen or b.id not in seen or not ta or not tb:
                continue
            route = world.routes.get(route_key(a.place, b.place, leg.mode)) or fallback_route(a.place, b.place, leg.mode)
            if route.minutes < MIN_ROUTING_MIN:
                continue
            stay = (ta.end - ta.arrive).total_seconds() / 60
            actual = (seen[b.id] - seen[a.id]).total_seconds() / 60 - stay
            rehearsed = (tb.arrive - ta.end).total_seconds() / 60
            buffer = MODE_BUFFER.get(leg.mode, 10)
            factor = (actual - buffer) / route.minutes
            if not FACTOR_RANGE[0] <= factor <= FACTOR_RANGE[1]:
                continue  # lingered, skipped ahead or checked in late: not a travel time
            legs.append({
                "from": a.name, "to": b.name, "day_index": d.index, "mode": leg.mode, "bucket": key,
                "routing_min": round(route.minutes, 1), "net_min": round(actual - buffer, 1),
                "actual_min": round(actual), "rehearsed_min": round(rehearsed), "factor": round(factor, 2),
            })
    return {"stops": stops, "legs": legs}


def aggregate(rows: list[dict]) -> dict[str, LearnedFactor]:
    """Bucket -> learned factor, from stored leg observations (dicts with plan_id, bucket, routing_min, net_min)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["bucket"]].append(r)
    out = {}
    for key, rs in groups.items():
        if len(rs) < MIN_LEGS:
            continue
        observed = sum(r["net_min"] for r in rs) / sum(r["routing_min"] for r in rs)
        prior = ROAD_FACTORS.get(key, 1.0)
        n = len(rs)
        f = (n * observed + PRIOR_WEIGHT * prior) / (n + PRIOR_WEIGHT)
        f = min(max(f, FACTOR_RANGE[0]), FACTOR_RANGE[1])
        out[key] = LearnedFactor(factor=round(f, 2), legs=n, trips=len({r["plan_id"] for r in rs}))
    return out
