"""The rule catalogue: 13 rules that read a simulation trace and emit breakpoints.

Every breakpoint carries one specific line of copy and the evidence behind it.
"""

from __future__ import annotations

import datetime as dt
import itertools
from collections import Counter
from typing import Callable

from .hours import DAY_NAMES, fmt_clock, fmt_day_clock
from .models import HOURS_MATTER, MEAL_CATEGORIES, Breakpoint, Evidence, Leg, Stop, WeatherSeries
from .simulator import DayTrace, Trace, VisitTrace
from .sun import sun_event
from .travel import fmt_minutes, haversine_km, leg_time

RAIN_THRESHOLD = 60.0
HEAT_THRESHOLD = 35.0
MAX_WALK_KM = 15.0
MAX_AWAKE_H = 16.0
MAX_MEAL_GAP = dt.timedelta(hours=5)
BACKTRACK_MIN_SAVING = 30.0
SUN_LEAD = dt.timedelta(minutes=15)  # arrive this long before the moment to actually see it

RULES: dict[str, dict] = {
    "closed_on_arrival": {"title": "Closed on arrival", "severity": "red"},
    "closing_soon": {"title": "Closing soon", "severity": "amber"},
    "impossible_leg": {"title": "Impossible leg", "severity": "red"},
    "missed_departure": {"title": "Missed departure", "severity": "red"},
    "missed_sun": {"title": "Missed sun moment", "severity": "red"},
    "rain_risk": {"title": "Rain risk", "severity": "amber"},
    "heat_risk": {"title": "Heat risk", "severity": "amber"},
    "over_budget": {"title": "Over budget", "severity": "red"},
    "fatigue": {"title": "Fatigue", "severity": "amber"},
    "meal_gap": {"title": "Meal gap", "severity": "amber"},
    "booking_needed": {"title": "Booking needed", "severity": "tip"},
    "backtracking": {"title": "Backtracking", "severity": "tip"},
    "unverified": {"title": "Unverified", "severity": "tip"},
}


def fmt_inr(x: float) -> str:
    n = int(round(x))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("-" if n < 0 else "") + "₹" + s


def _bp(
    trace: Trace,
    rule_id: str,
    day_index: int,
    anchor: str,
    when: dt.datetime,
    message: str,
    evidence: list[Evidence],
    stop: Stop | None = None,
    title: str | None = None,
    traveller_id: str | None = None,
) -> Breakpoint:
    meta = RULES[rule_id]
    return Breakpoint(
        id=Breakpoint.make_id(rule_id, day_index, anchor),
        rule_id=rule_id,
        severity=meta["severity"],
        title=title or meta["title"],
        message=message,
        day_index=day_index,
        stop_id=stop.id if stop else None,
        stop_name=stop.name if stop else None,
        traveller_id=traveller_id,
        sim_time=when,
        t=round(trace.minutes(when), 2),
        lat=stop.place.lat if stop else None,
        lon=stop.place.lon if stop else None,
        evidence=evidence,
    )


def _hours_evidence(visit: VisitTrace) -> Evidence:
    src = "plan text"
    fetched = None
    for f in visit.stop.place.facts:
        if f.kind == "opening_hours":
            src, fetched = f.source, f.fetched_at
            break
    label = visit.hours.describe_day(visit.start.date()) if visit.hours else "Hours unknown"
    return Evidence(kind="opening_hours", label=label, source=src, fetched_at=fetched)


def _visits(trace: Trace):
    for d in trace.days:
        for v in d.visits:
            yield d, v


# --------------------------------------------------------------------------- rules


def closed_on_arrival(trace: Trace) -> list[Breakpoint]:
    out = []
    for d, v in _visits(trace):
        if not v.hours or v.hours.is_open(v.start):
            continue
        date = v.start.date()
        if v.hours.closed_all_day(date):
            msg = f"Closed on {DAY_NAMES[date.weekday()]}s. You arrive {fmt_day_clock(v.start)}."
        else:
            nxt = v.hours.next_open(v.start, within=dt.timedelta(hours=20))
            if nxt and nxt.date() == date:
                msg = f"Closed at {fmt_clock(v.start)}; reopens {fmt_clock(nxt)}."
            else:
                msg = f"Closed by {fmt_clock(v.start)}; you arrive after closing."
        out.append(_bp(trace, "closed_on_arrival", d.day.index, v.stop.id, v.start, msg, [_hours_evidence(v)], v.stop))
    return out


def closing_soon(trace: Trace) -> list[Breakpoint]:
    out = []
    for d, v in _visits(trace):
        if not v.hours or v.hours.always:
            continue
        iv = v.hours.interval_at(v.start)
        if not iv or iv[1] >= v.end:
            continue
        got = (iv[1] - v.start).total_seconds() / 60
        msg = f"Closes {fmt_clock(iv[1])}; you get {fmt_minutes(got)} of your planned {fmt_minutes(v.stop.duration_min)}."
        out.append(_bp(trace, "closing_soon", d.day.index, v.stop.id, v.start, msg, [_hours_evidence(v)], v.stop))
    return out


def impossible_leg(trace: Trace) -> list[Breakpoint]:
    out = []
    for d in trace.days:
        visits = {v.index: v for v in d.visits}
        for lt in d.legs:
            if lt.leg.fixed_departure:
                continue
            prev, nxt = visits[lt.index], visits[lt.index + 1]
            claim = lt.leg.planned_minutes
            if claim is None and prev.planned_start and nxt.planned_start:
                planned_end = prev.planned_start + dt.timedelta(minutes=prev.stop.duration_min)
                gap = (nxt.planned_start - planned_end).total_seconds() / 60
                # A negative gap means the plan's times overlap (or, in live mode, you're
                # already past the next start): that's lateness, not a claim about this road.
                claim = gap if gap >= 0 else None
            if claim is None:
                continue
            if lt.travel_min <= claim * 1.25 or lt.travel_min - claim < 15:
                continue
            road = lt.leg.road_type or nxt.stop.place.road_type
            title = f"{road.capitalize()} road: {fmt_minutes(lt.travel_min)}, not {fmt_minutes(claim)}" if road in ("ghat", "hill") else None
            msg = f"{prev.stop.name} → {nxt.stop.name} takes {fmt_minutes(lt.travel_min)}; the plan allows {fmt_minutes(claim)}."
            if nxt.planned_start and lt.arrive > nxt.planned_start:
                msg += f" You arrive {fmt_clock(lt.arrive)}, not {fmt_clock(nxt.planned_start)}."
            ev = list(lt.evidence)
            if lt.leg.planned_minutes is not None:
                ev.append(Evidence(kind="plan", label=f"Plan says {fmt_minutes(claim)}", source="plan text"))
            out.append(
                _bp(trace, "impossible_leg", d.day.index, f"{prev.stop.id}>{nxt.stop.id}", lt.arrive, msg, ev, nxt.stop, title=title)
            )
    return out


def missed_departure(trace: Trace) -> list[Breakpoint]:
    out = []
    for d in trace.days:
        for lt in d.legs:
            if not lt.missed_departure:
                continue
            what = lt.leg.service or f"{lt.leg.mode} to {lt.to_stop.name}"
            msg = f"Last {what} leaves {fmt_clock(lt.missed_departure)}; you reach {lt.from_stop.name} at {fmt_clock(lt.ready)}."
            deps = ", ".join(lt.leg.departures or [lt.leg.fixed_departure or ""])
            ev = [Evidence(kind="timetable", label=f"Departures: {deps} (verify before booking)", source="timetable")]
            out.append(
                _bp(trace, "missed_departure", d.day.index, f"dep>{lt.to_stop.id}", lt.ready, msg, ev, lt.from_stop)
            )
    # A train, bus or flight written as a timed stop: reaching it after its time means missing it.
    for d, v in _visits(trace):
        if v.index == 0 or v.stop.category != "transit" or not v.planned_start:
            continue
        day = d.day
        came_by = day.legs[v.index - 1].mode if v.index - 1 < len(day.legs) else None
        leaves = day.legs[v.index] if v.index < len(day.legs) else None
        if came_by not in ("cab", "car", "bike", "walk"):
            continue  # arriving on the train itself: being late is the train's doing
        if leaves and (leaves.fixed_departure or leaves.departures):
            continue  # the timetable rule above covers it
        if v.arrive <= v.planned_start + dt.timedelta(minutes=1):
            continue
        late = round((v.arrive - v.planned_start).total_seconds() / 60)
        msg = f"{v.stop.name} is at {fmt_clock(v.planned_start)}; you get there at {fmt_clock(v.arrive)}, {late} min late."
        ev = [Evidence(kind="timetable", label=f"Departure {fmt_clock(v.planned_start)}, from your plan", source="plan")]
        out.append(_bp(trace, "missed_departure", d.day.index, v.stop.id, v.arrive, msg, ev, v.stop))
    return out


def missed_sun(trace: Trace) -> list[Breakpoint]:
    out = []
    tz = trace.plan.tz_offset_min
    for d, v in _visits(trace):
        moment = v.stop.flags.sun
        if not moment or v.stop.place.lat is None or v.stop.place.lon is None:
            continue
        s = sun_event(v.start.date(), v.stop.place.lat, v.stop.place.lon, tz, moment)
        if s is None:
            continue
        ev = [Evidence(kind="sun", label=f"{moment.capitalize()} {fmt_clock(s)} on {v.start:%a %d %b}", source="sun table (computed, NOAA)")]
        if v.start > s - SUN_LEAD:
            late = (v.start - s).total_seconds() / 60
            msg = f"{v.stop.name}: arrive {fmt_clock(v.start)}, {moment} {fmt_clock(s)}"
            if late >= 1:
                msg += f" ({fmt_minutes(late)} late)."
            else:
                msg += f"; be there by {fmt_clock(s - SUN_LEAD)} to see it."
            out.append(_bp(trace, "missed_sun", d.day.index, v.stop.id, v.start, msg, ev, v.stop, title=f"Missed {moment}"))
        elif v.end < s - dt.timedelta(minutes=30):
            msg = f"{v.stop.name}: you leave {fmt_clock(v.end)}, {fmt_minutes((s - v.end).total_seconds() / 60)} before {moment} at {fmt_clock(s)}."
            out.append(_bp(trace, "missed_sun", d.day.index, v.stop.id, v.end, msg, ev, v.stop, title=f"Missed {moment}"))
    return out


def _series_for(trace: Trace, stop: Stop) -> WeatherSeries | None:
    if stop.place.lat is None or stop.place.lon is None:
        return None
    best, best_km = None, 60.0
    for s in trace.world.weather:
        km = haversine_km(stop.place.lat, stop.place.lon, s.lat, s.lon)
        if km < best_km:
            best, best_km = s, km
    return best


def _hours_between(a: dt.datetime, b: dt.datetime):
    t = a.replace(minute=0, second=0, microsecond=0)
    while t < b:
        yield t
        t += dt.timedelta(hours=1)


def rain_risk(trace: Trace) -> list[Breakpoint]:
    out = []
    for d, v in _visits(trace):
        if not v.stop.flags.outdoor:
            continue
        series = _series_for(trace, v.stop)
        if not series:
            continue
        worst = None
        for h in _hours_between(v.start, v.end):
            w = series.hours.get(h.strftime("%Y-%m-%dT%H:00"))
            if w and w.precip_prob is not None and (worst is None or w.precip_prob > worst[1]):
                worst = (h, w.precip_prob)
        if worst and worst[1] > RAIN_THRESHOLD:
            msg = f"{worst[1]:.0f}% chance of rain at {fmt_clock(worst[0])} while you're outdoors at {v.stop.name}."
            ev = [Evidence(kind="forecast", label=f"Rain {worst[1]:.0f}% at {worst[0]:%H:00}", source=series.source, fetched_at=series.fetched_at)]
            out.append(_bp(trace, "rain_risk", d.day.index, v.stop.id, v.start, msg, ev, v.stop))
    return out


def heat_risk(trace: Trace) -> list[Breakpoint]:
    out = []
    for d, v in _visits(trace):
        if not v.stop.flags.outdoor:
            continue
        series = _series_for(trace, v.stop)
        if not series:
            continue
        worst = None
        for h in _hours_between(v.start, v.end):
            if not 12 <= h.hour < 16:
                continue
            w = series.hours.get(h.strftime("%Y-%m-%dT%H:00"))
            if w and w.temp_c is not None and (worst is None or w.temp_c > worst[1]):
                worst = (h, w.temp_c)
        if worst and worst[1] > HEAT_THRESHOLD:
            msg = f"{worst[1]:.0f}°C at {fmt_clock(worst[0])}, outdoors at {v.stop.name}."
            ev = [Evidence(kind="forecast", label=f"{worst[1]:.0f}°C at {worst[0]:%H:00}", source=series.source, fetched_at=series.fetched_at)]
            out.append(_bp(trace, "heat_risk", d.day.index, v.stop.id, v.start, msg, ev, v.stop))
    return out


def over_budget(trace: Trace) -> list[Breakpoint]:
    out = []
    events = sorted(trace.spend, key=lambda e: e.at)
    total = sum(e.amount_pp for e in events)
    for tr in trace.plan.effective_travellers():
        if tr.budget_cap is None:
            continue
        running = 0.0
        for e in events:
            running += e.amount_pp
            if running > tr.budget_cap + 0.5:
                stop = None
                if e.stop_id:
                    found = trace.plan.find_stop(e.stop_id)
                    stop = found[0].stops[found[1]] if found else None
                who = "per person" if tr.id == "group" else f"for {tr.name}"
                msg = f"Trip costs {fmt_inr(total)} {who}; cap is {fmt_inr(tr.budget_cap)} ({fmt_inr(total - tr.budget_cap)} over)."
                ev = [Evidence(kind="budget", label=f"Cap crossed at {e.label}, {fmt_day_clock(e.at)}", source="plan costs")]
                out.append(_bp(trace, "over_budget", e.day_index, f"budget:{tr.id}", e.at, msg, ev, stop, traveller_id=tr.id))
                break
    return out


def fatigue(trace: Trace) -> list[Breakpoint]:
    out = []
    for d in trace.days:
        if not d.visits:
            continue
        awake = (d.end - d.wake).total_seconds() / 3600
        parts = []
        if d.walk_km > MAX_WALK_KM:
            parts.append(f"{d.walk_km:.1f} km on foot")
        if awake > MAX_AWAKE_H:
            parts.append(f"{awake:.1f} h awake")
        if not parts:
            continue
        last = d.visits[-1]
        msg = f"Day {d.day.index + 1}: " + " and ".join(parts) + f" (limits {MAX_WALK_KM:g} km, {MAX_AWAKE_H:g} h)."
        ev = [Evidence(kind="state", label=f"Up {fmt_clock(d.wake)} to {fmt_clock(d.end)}, walking {d.walk_km:.1f} km (estimated)", source="simulated state")]
        out.append(_bp(trace, "fatigue", d.day.index, "fatigue", d.end, msg, ev, last.stop))
    return out


def _is_meal(stop: Stop) -> bool:
    return stop.flags.meal or stop.category in MEAL_CATEGORIES


def meal_gap(trace: Trace) -> list[Breakpoint]:
    out = []
    for d in trace.days:
        if not d.visits:
            continue
        last = d.wake + dt.timedelta(minutes=30)
        last_label = "breakfast (assumed)"
        meals = [v.stop.name for v in d.visits if _is_meal(v.stop)]
        ev = [Evidence(kind="state", label=f"Meal stops on Day {d.day.index + 1}: " + (", ".join(meals) or "none"), source="simulated state")]

        def flag(gap_from: dt.datetime, from_label: str, gap_to: dt.datetime, to_label: str) -> None:
            when = gap_from + MAX_MEAL_GAP
            anchor = d.visits[0]
            for v in d.visits:
                if v.start <= when:
                    anchor = v
            hrs = (gap_to - gap_from).total_seconds() / 3600
            msg = f"No meal from {from_label} until {to_label}: {hrs:.1f} h."
            out.append(_bp(trace, "meal_gap", d.day.index, f"meal:{gap_from:%H%M}", when, msg, ev, anchor.stop))

        for v in d.visits:
            if not _is_meal(v.stop):
                continue
            if v.start - last > MAX_MEAL_GAP:
                flag(last, last_label, v.start, f"{v.stop.name} at {fmt_clock(v.start)}")
            last, last_label = v.end, fmt_clock(v.end)
        if d.end - last > MAX_MEAL_GAP:
            flag(last, last_label, d.end, f"the day ends at {fmt_clock(d.end)}")
    return out


def booking_needed(trace: Trace) -> list[Breakpoint]:
    out = []
    for d, v in _visits(trace):
        if not v.stop.flags.booking_needed:
            continue
        facts = [f for f in v.stop.place.facts if f.kind in ("permit", "booking")]
        msg = facts[0].label if facts else "Needs a permit, a timed entry or sells out; book before you go."
        if not msg.endswith("."):
            msg += "."
        ev = facts or [Evidence(kind="booking", label="Marked as booking needed", source="plan text")]
        out.append(_bp(trace, "booking_needed", d.day.index, v.stop.id, v.start, f"{v.stop.name}: {msg}", ev, v.stop))
    return out


def _order_minutes(trace: Trace, stops: list[Stop], mode: str, depart: dt.datetime) -> float:
    total = 0.0
    for a, b in zip(stops, stops[1:]):
        m, _, _ = leg_time(a.place, b.place, Leg(mode=mode), trace.world, depart)
        total += m
    return total


def is_anchor(stop: Stop, index: int, n: int) -> bool:
    """Stops a reorder must not move: ends of the day, meals, sun moments, transit, must-keep."""
    return (
        index == 0
        or index == n - 1
        or _is_meal(stop)
        or stop.flags.sun is not None
        or stop.category in ("transit", "event")
        or not stop.flags.optional
    )


def best_order(trace: Trace, d: DayTrace) -> tuple[list[Stop], float, float] | None:
    stops = d.day.stops
    if len(stops) < 4 or any(l.fixed_departure for l in d.day.legs) or any(s.place.lat is None for s in stops):
        return None
    free_idx = [i for i, s in enumerate(stops) if not is_anchor(s, i, len(stops))]
    if len(free_idx) < 2 or len(free_idx) > 7:
        return None
    # Sights only move within their block (between meals, sun moments and fixed stops),
    # so a reorder never pushes a morning sight past lunch or an evening one into the morning.
    blocks: list[list[int]] = []
    for i in free_idx:
        if blocks and blocks[-1][-1] == i - 1:
            blocks[-1].append(i)
        else:
            blocks.append([i])
    blocks = [bl for bl in blocks if len(bl) > 1]
    if not blocks:
        return None
    modes = Counter(l.mode for l in d.day.legs if l.mode != "walk")
    mode = modes.most_common(1)[0][0] if modes else "walk"
    current = _order_minutes(trace, stops, mode, d.wake)
    best, best_min = stops, current
    for perms in itertools.product(*(itertools.permutations([stops[i] for i in bl]) for bl in blocks)):
        cand = list(stops)
        for bl, perm in zip(blocks, perms):
            for i, s in zip(bl, perm):
                cand[i] = s
        m = _order_minutes(trace, cand, mode, d.wake)
        if m < best_min - 0.01:
            best, best_min = cand, m
    return best, current, best_min


def backtracking(trace: Trace) -> list[Breakpoint]:
    out = []
    for d in trace.days:
        res = best_order(trace, d)
        if not res:
            continue
        order, cur, best = res
        if cur - best <= BACKTRACK_MIN_SAVING:
            continue
        msg = f"Reordering Day {d.day.index + 1} saves {fmt_minutes(cur - best)}: " + " → ".join(s.name for s in order) + "."
        ev = [Evidence(kind="route", label=f"Travel {fmt_minutes(cur)} as planned vs {fmt_minutes(best)} reordered", source="route optimiser")]
        out.append(_bp(trace, "backtracking", d.day.index, "order", d.visits[0].start, msg, ev, d.visits[0].stop))
    return out


def needs_hours(stop: Stop) -> bool:
    return stop.category in HOURS_MATTER


def stop_verified(stop: Stop) -> bool:
    from .hours import try_parse

    hours_ok = (not needs_hours(stop)) or try_parse(stop.place.opening_hours) is not None
    return hours_ok and stop.cost_pp is not None and stop.place.lat is not None


def unverified(trace: Trace) -> list[Breakpoint]:
    from .hours import try_parse

    out = []
    for d, v in _visits(trace):
        missing = []
        if v.stop.place.lat is None:
            missing.append("location")
        if needs_hours(v.stop) and try_parse(v.stop.place.opening_hours) is None:
            missing.append("opening hours")
        if v.stop.cost_pp is None:
            missing.append("price")
        if not missing:
            continue
        msg = f"No {' or '.join(missing)} found for {v.stop.name}; check before you go."
        ev = [Evidence(kind="coverage", label="Missing: " + ", ".join(missing), source="data coverage")]
        out.append(_bp(trace, "unverified", d.day.index, v.stop.id, v.start, msg, ev, v.stop))
    return out


ALL_RULES: list[Callable[[Trace], list[Breakpoint]]] = [
    closed_on_arrival,
    closing_soon,
    impossible_leg,
    missed_departure,
    missed_sun,
    rain_risk,
    heat_risk,
    over_budget,
    fatigue,
    meal_gap,
    booking_needed,
    backtracking,
    unverified,
]


def run_rules(trace: Trace) -> list[Breakpoint]:
    seen: set[str] = set()
    out: list[Breakpoint] = []
    for rule in ALL_RULES:
        for bp in rule(trace):
            if bp.id not in seen:
                seen.add(bp.id)
                out.append(bp)
    order = {"red": 0, "amber": 1, "tip": 2}
    out.sort(key=lambda b: (b.t, order[b.severity]))
    return out
