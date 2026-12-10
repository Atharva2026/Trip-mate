"""Plan B for rain: swap a day's main outdoor stop for a sheltered place nearby.

Each swap is rehearsed, and offered only if the rest of the day still works.
Candidates come from the plan's nearby places (see places.py) and from the
curated alternatives in the world snapshot.
"""

from __future__ import annotations

import re

from services.engine import operators as ops
from services.engine.models import Alternative, Plan, World
from services.engine.rehearse import rehearse
from services.engine.travel import haversine_km

SHELTERED = {"temple", "museum", "cave"}  # roofed, or rock overhead
NOT_SHELTERED = re.compile(r"\b(ruin|ruins|ruined|archaeological|open[- ]air|world heritage|monument of national importance)", re.I)
MAX_KM = 12
TRIES = 6
MAX_DROP = 5  # a tip or two is fine; more means the swap hurts the day


def _key(b) -> tuple[str, str | None]:
    return (b.rule_id, b.stop_id)


def _target(day, rain_ids: set[str]):
    """The stop rain would spoil most: one the forecast flags, else the day's longest outdoor visit."""
    pool = [s for s in day.stops if s.flags.outdoor and s.category not in ("meal", "transit", "stay")
            and not s.flags.sun and s.place.lat is not None]
    flagged = [s for s in pool if s.id in rain_ids]
    pool = flagged or pool
    return max(pool, key=lambda s: s.duration_min) if pool else None


def _candidates(stop, places: list[dict], world: World) -> list[dict]:
    out = []
    for p in places:
        hints = " ".join([p.get("description") or "", *(p.get("types") or [])])
        if p.get("category") not in SHELTERED or NOT_SHELTERED.search(hints):
            continue
        out.append({**p, "km": haversine_km(stop.place.lat, stop.place.lon, p["lat"], p["lon"])})
    for a in world.alternatives:
        if a.for_stop == stop.id and a.category in SHELTERED:
            out.append({"name": a.name, "category": a.category, "lat": a.lat, "lon": a.lon, "opening_hours": a.opening_hours,
                        "entry_fee": a.entry_fee, "duration_min": stop.duration_min, "source": a.source,
                        "km": haversine_km(stop.place.lat, stop.place.lon, a.lat, a.lon)})
    out = [c for c in out if c["km"] <= MAX_KM]
    return sorted(out, key=lambda c: c["km"])[:TRIES]


def swap_in(plan: Plan, stop_id: str, c: dict) -> Plan:
    alt = Alternative(for_stop=stop_id, name=c["name"], category=c["category"], lat=c["lat"], lon=c["lon"],
                      opening_hours=c.get("opening_hours"), entry_fee=c.get("entry_fee"),
                      source=c.get("source") or "Wikimedia and OpenStreetMap")
    p = ops.swap(plan, stop_id, alt)
    day, i = p.find_stop(next(s.id for d in p.days for s in d.stops if s.id.startswith(f"{stop_id}-alt-")))
    new = day.stops[i]
    new.flags.outdoor, new.flags.sun, new.flags.booking_needed = False, None, False
    new.duration_min = c.get("duration_min") or new.duration_min
    new.cost_pp = c.get("entry_fee")
    new.source_ref = "Rain plan"
    return p


def judge(plan: Plan, world: World, base, day_index: int, changed: Plan):
    """Problems the swap adds to that day, the replacement's own included, and the new result."""
    res = rehearse(changed, world)
    before = {_key(b) for b in base.breakpoints if b.day_index == day_index}
    fresh = [b for b in res.breakpoints if b.day_index == day_index and b.severity != "tip" and _key(b) not in before]
    return res, fresh


def rain_plans(plan: Plan, world: World, places: list[dict]) -> list[dict]:
    base = rehearse(plan, world)
    rain = {b.stop_id: b for b in base.breakpoints if b.rule_id == "rain_risk"}
    out = []
    for day in plan.days:
        stop = _target(day, set(rain))
        if not stop:
            continue
        best = None
        for c in _candidates(stop, places, world):
            changed = swap_in(plan, stop.id, c)
            res, fresh = judge(plan, world, base, day.index, changed)
            if any(b.severity == "red" for b in fresh) or res.score < base.score - MAX_DROP:
                continue
            rank = (len(fresh), -res.score, c["km"])
            if best is None or rank < best[0]:
                best = (rank, c, changed, res, fresh)
        if not best:
            continue
        _, c, changed, res, fresh = best
        risk = rain.get(stop.id)
        out.append({
            "day_index": day.index,
            "stop_id": stop.id,
            "stop_name": stop.name,
            "forecast": risk.message if risk else None,
            "alt": {k: c.get(k) for k in ("name", "category", "label", "description", "image", "thumb", "image_page",
                                          "wikipedia")} | {"km": round(c["km"], 1)},
            "score_before": base.score,
            "score_after": res.score,
            "new_problems": [{"title": b.title, "severity": b.severity, "message": b.message} for b in fresh],
            "doc": changed.model_dump(mode="json"),
        })
    return out
