"""Repair operators: pure plan transforms (shift time, reorder, swap, change
transport, move to another day, drop). Each returns a new Plan and never
mutates its input. The engine decides whether a transformed plan is better.
"""

from __future__ import annotations

import datetime as dt
import uuid

from .models import Alternative, Day, Leg, Place, Evidence, Plan, Stop
from .simulator import parse_hhmm


def hhmm(t: dt.datetime | dt.time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def _minutes(s: str | None) -> int | None:
    t = parse_hhmm(s)
    return t.hour * 60 + t.minute if t else None


def _fmt(m: int) -> str:
    m = max(0, min(m, 23 * 60 + 59))
    return f"{m // 60:02d}:{m % 60:02d}"


def _copy(plan: Plan) -> Plan:
    p = plan.model_copy(deep=True)
    p.version = plan.version + 1
    return p


def _day(plan: Plan, day_index: int) -> Day:
    for d in plan.days:
        if d.index == day_index:
            return d
    raise KeyError(day_index)


def _locate(plan: Plan, stop_id: str) -> tuple[Day, int]:
    found = plan.find_stop(stop_id)
    if not found:
        raise KeyError(stop_id)
    return found


def shift_time(plan: Plan, stop_id: str, new_start: str) -> Plan:
    """Move one stop's planned start; push later stops that would now overlap."""
    p = _copy(plan)
    day, i = _locate(p, stop_id)
    day.stops[i].planned_start = new_start
    end = (_minutes(new_start) or 0) + day.stops[i].duration_min
    for s in day.stops[i + 1:]:
        st = _minutes(s.planned_start)
        if st is None:
            continue
        if st < end:
            s.planned_start = _fmt(end)
            st = end
        end = st + s.duration_min
    return p


def shift_block(plan: Plan, day_index: int, upto_index: int, delta_min: int) -> Plan:
    """Shift stops 0..upto_index of a day by delta (negative = earlier)."""
    p = _copy(plan)
    day = _day(p, day_index)
    for s in day.stops[: upto_index + 1]:
        m = _minutes(s.planned_start)
        if m is not None:
            s.planned_start = _fmt(m + delta_min)
    wake = _minutes(day.wake_time)
    first = _minutes(day.stops[0].planned_start) if day.stops else None
    if wake is not None and first is not None and first - 30 < wake:
        day.wake_time = _fmt(first - 30)
    return p


def shift_rest(plan: Plan, day_index: int, from_index: int, delta_min: int) -> Plan:
    """Shift stops from_index..end of a day by delta (positive = later)."""
    p = _copy(plan)
    day = _day(p, day_index)
    for s in day.stops[from_index:]:
        m = _minutes(s.planned_start)
        if m is not None:
            s.planned_start = _fmt(m + delta_min)
    # The plan's claim for the leg into from_index no longer holds.
    if from_index > 0 and from_index - 1 < len(day.legs):
        day.legs[from_index - 1].planned_minutes = None
    return p


def _reflow(day: Day, from_index: int) -> None:
    """After a structural change, let times from ``from_index`` flow from the simulation,
    keeping sun-moment stops and fixed departures as anchors."""
    for s in day.stops[from_index:]:
        if s.flags.sun is None:
            s.planned_start = None
    for leg in day.legs[max(0, from_index - 1):]:
        leg.planned_minutes = None


def _default_leg(day: Day, near: int) -> Leg:
    modes = [l.mode for l in day.legs if l.mode not in ("train", "bus", "ferry", "flight")]
    return Leg(mode=modes[0] if modes else "cab")


def set_order(plan: Plan, day_index: int, order: list[str]) -> Plan:
    """Put a day's stops in ``order`` (stop ids), keeping legs whose ends stay adjacent."""
    p = _copy(plan)
    day = p.days[day_index]
    by_id = {s.id: s for s in day.stops}
    stops = [by_id[i] for i in order]
    first = next((k for k, (a, b) in enumerate(zip(day.stops, stops)) if a.id != b.id), None)
    if first is None:
        return p
    old_pairs = {(day.stops[k].id, day.stops[k + 1].id): day.leg(k) for k in range(len(day.stops) - 1)}
    legs = []
    for k in range(len(stops) - 1):
        leg = old_pairs.get((stops[k].id, stops[k + 1].id))
        legs.append(leg.model_copy() if leg else _default_leg(day, k))
    day.stops, day.legs = stops, legs
    _reflow(day, first)
    return p


def reorder(plan: Plan, stop_id: str, new_index: int) -> Plan:
    p = _copy(plan)
    day, i = _locate(p, stop_id)
    if new_index == i:
        return p
    stops = list(day.stops)
    s = stops.pop(i)
    stops.insert(new_index, s)
    # Rebuild legs: keep a leg if its endpoints are still adjacent, else a default.
    old_pairs = {(day.stops[k].id, day.stops[k + 1].id): day.leg(k) for k in range(len(day.stops) - 1)}
    legs = []
    for k in range(len(stops) - 1):
        leg = old_pairs.get((stops[k].id, stops[k + 1].id))
        legs.append(leg.model_copy() if leg else _default_leg(day, k))
    day.stops, day.legs = stops, legs
    _reflow(day, min(i, new_index))
    return p


def drop(plan: Plan, stop_id: str) -> Plan:
    p = _copy(plan)
    day, i = _locate(p, stop_id)
    stops = list(day.stops)
    stops.pop(i)
    legs = list(day.legs)
    if i == 0:
        legs = legs[1:]
    elif i == len(day.stops) - 1:
        legs = legs[:-1]
    else:
        # Join neighbours with the leg that used to leave the dropped stop.
        joined = legs[i].model_copy()
        joined.planned_minutes = None
        legs = legs[: i - 1] + [joined] + legs[i + 1:]
    day.stops, day.legs = stops, legs
    return p


def move_to_day(plan: Plan, stop_id: str, day_index: int, position: int) -> Plan:
    p = _copy(plan)
    src, i = _locate(p, stop_id)
    stop = src.stops[i]
    p2 = drop(p, stop_id)
    p2.version = p.version
    dst = _day(p2, day_index)
    position = max(1, min(position, len(dst.stops)))
    moved = stop.model_copy(deep=True)
    if moved.flags.sun is None:
        moved.planned_start = None
    dst.stops.insert(position, moved)
    dst.legs.insert(position - 1, _default_leg(dst, position))
    _reflow(dst, position)
    return p2


def swap(plan: Plan, stop_id: str, alt: Alternative) -> Plan:
    p = _copy(plan)
    day, i = _locate(p, stop_id)
    old = day.stops[i]
    facts = [Evidence(kind="location", label=f"{alt.name} ({alt.lat:.4f}, {alt.lon:.4f})", source=alt.source)]
    if alt.opening_hours:
        facts.append(Evidence(kind="opening_hours", label=alt.opening_hours, source=alt.source))
    day.stops[i] = Stop(
        id=f"{old.id}-alt-{uuid.uuid5(uuid.NAMESPACE_URL, alt.name).hex[:4]}",
        name=alt.name,
        category=alt.category,
        place=Place(name=alt.name, lat=alt.lat, lon=alt.lon, opening_hours=alt.opening_hours, entry_fee=alt.entry_fee,
                    road_type=old.place.road_type, facts=facts, resolved=True),
        planned_start=old.planned_start,
        duration_min=old.duration_min,
        cost_pp=alt.entry_fee if alt.entry_fee is not None else old.cost_pp,
        flags=old.flags.model_copy(),
    )
    if i > 0:
        day.legs[i - 1].planned_minutes = None
    return p


def change_mode(plan: Plan, day_index: int, leg_index: int, mode: str, extra_cost_pp: float = 0.0) -> Plan:
    p = _copy(plan)
    day = _day(p, day_index)
    leg = day.legs[leg_index]
    leg.mode = mode  # type: ignore[assignment]
    leg.fixed_departure = None
    leg.departures = []
    leg.cost_pp = (leg.cost_pp or 0) + extra_cost_pp
    return p


def materialize(plan: Plan, timings: dict[str, dt.datetime]) -> Plan:
    """Write simulated start times into stops that have no planned start."""
    for d in plan.days:
        for s in d.stops:
            if s.planned_start is None and s.id in timings:
                s.planned_start = hhmm(timings[s.id])
    return plan


def insert_stop(plan: Plan, day_index: int, stop: Stop) -> Plan:
    """Add a stop to a day where it costs the least extra travel.

    It never goes before the day's first stop, nor after a closing departure.
    Neighbouring anchors keep their times; the simulation shows what moves.
    """
    from .travel import haversine_km

    p = _copy(plan)
    day = _day(p, day_index)
    n = len(day.stops)
    if n == 0:
        day.stops, day.legs = [stop], []
        return p

    def km(a: Stop, b: Stop) -> float:
        if a.place.lat is None or b.place.lat is None or stop.place.lat is None:
            return 50.0
        return haversine_km(a.place.lat, a.place.lon, b.place.lat, b.place.lon)

    last = n - 1 if n > 1 and day.stops[-1].category == "transit" else n
    best_pos, best_cost = n, float("inf")
    for pos in range(1, max(1, last) + 1):
        prev = day.stops[pos - 1]
        cost = km(prev, stop)
        if pos < n:
            cost += km(stop, day.stops[pos]) - km(prev, day.stops[pos])
        if cost < best_cost - 1e-9:
            best_pos, best_cost = pos, cost

    def leg(a: Stop, b: Stop) -> Leg:
        return Leg(mode="walk") if km(a, b) < 1.0 else _default_leg(day, best_pos)

    stops = day.stops[:best_pos] + [stop] + day.stops[best_pos:]
    legs = list(day.legs)
    if best_pos < n:
        legs[best_pos - 1: best_pos] = [leg(stops[best_pos - 1], stop), leg(stop, stops[best_pos + 1])]
    else:
        legs.append(leg(stops[best_pos - 1], stop))
    day.stops, day.legs = stops, legs
    return p
