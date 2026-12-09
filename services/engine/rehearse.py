"""Engine entry point: simulate a plan, run the rules, score it, build playback data."""

from __future__ import annotations

import datetime as dt
import time

from .models import (
    Meters,
    PathSegment,
    Plan,
    RehearsalResult,
    StopTiming,
    SunDay,
    TimelineEvent,
    World,
)
from .rules import RAIN_THRESHOLD, _series_for, best_order, run_rules
from .score import counts, data_confidence, reality_score
from .simulator import Trace, simulate
from .sun import sun_times


def _day_center(trace: Trace, day_index: int) -> tuple[float, float] | None:
    pts = [
        (v.stop.place.lat, v.stop.place.lon)
        for d in trace.days
        if d.day.index == day_index
        for v in d.visits
        if v.stop.place.lat is not None and v.stop.place.lon is not None
    ]
    if not pts:
        return None
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _rain_hours(trace: Trace, visit) -> float:
    if not visit.stop.flags.outdoor:
        return 0.0
    series = _series_for(trace, visit.stop)
    if not series:
        return 0.0
    hours = 0.0
    t = visit.start
    while t < visit.end:
        nxt = min(visit.end, t.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1))
        w = series.hours.get(t.strftime("%Y-%m-%dT%H:00"))
        if w and w.precip_prob is not None and w.precip_prob > RAIN_THRESHOLD:
            hours += (nxt - t).total_seconds() / 3600
        t = nxt
    return hours


def _verified_tips(plan: Plan, world: World, trace: Trace, bps: list[Breakpoint]) -> list[Breakpoint]:
    """Drop a "reorder to save time" tip unless the reordered day rehearses no worse."""
    from .operators import set_order

    def problems(b: list[Breakpoint], day: int) -> int:
        return sum(1 for x in b if x.day_index == day and x.severity != "tip")

    out = []
    for b in bps:
        if b.rule_id == "backtracking":
            dtrace = next((d for d in trace.days if d.day.index == b.day_index), None)
            found = best_order(trace, dtrace) if dtrace else None
            if not found:
                continue
            cand = set_order(plan, next(i for i, d in enumerate(plan.days) if d.index == b.day_index), [s.id for s in found[0]])
            if problems(run_rules(simulate(cand, world)), b.day_index) > problems(bps, b.day_index):
                continue
        out.append(b)
    return out


def rehearse(plan: Plan, world: World | None = None) -> RehearsalResult:
    started = time.perf_counter()
    world = world or World()
    trace = simulate(plan, world)
    breakpoints = _verified_tips(plan, world, trace, run_rules(trace))

    # Timeline frames with live meters --------------------------------------
    spend_events = sorted(trace.spend, key=lambda e: e.at)
    # The group budget only: squad members' private caps must never reach the timeline.
    budget = plan.budget_pp

    def spent_by(t: dt.datetime) -> float:
        return round(sum(e.amount_pp for e in spend_events if e.at <= t), 2)

    timeline: list[TimelineEvent] = []
    stops: list[StopTiming] = []
    path: list[PathSegment] = []
    rain_total = 0.0
    for d in trace.days:
        walk = 0.0
        legs = {lt.index: lt for lt in d.legs}
        for v in d.visits:
            lt = legs.get(v.index - 1)
            if lt:
                if lt.waited_for_departure and lt.depart > lt.ready:
                    timeline.append(
                        TimelineEvent(
                            kind="wait", day_index=d.day.index, stop_id=lt.from_stop.id, stop_name=lt.from_stop.name,
                            start=lt.ready, end=lt.depart, t0=trace.minutes(lt.ready), t1=trace.minutes(lt.depart),
                            lat=lt.from_stop.place.lat, lon=lt.from_stop.place.lon,
                            meters=Meters(spend_pp=spent_by(lt.ready), budget_pp=budget, walk_km_today=round(walk, 1),
                                          awake_h=round((lt.ready - d.wake).total_seconds() / 3600, 1), rain_risk_outdoor_h=round(rain_total, 1)),
                            note=f"Waiting for the {lt.depart:%H:%M} departure",
                        )
                    )
                if lt.leg.mode == "walk":
                    walk += lt.route.km
                timeline.append(
                    TimelineEvent(
                        kind="travel", day_index=d.day.index, stop_id=v.stop.id, stop_name=v.stop.name,
                        start=lt.depart, end=lt.arrive, t0=trace.minutes(lt.depart), t1=trace.minutes(lt.arrive),
                        mode=lt.leg.mode, lat=v.stop.place.lat, lon=v.stop.place.lon,
                        meters=Meters(spend_pp=spent_by(lt.depart), budget_pp=budget, walk_km_today=round(walk, 1),
                                      awake_h=round((lt.depart - d.wake).total_seconds() / 3600, 1), rain_risk_outdoor_h=round(rain_total, 1)),
                    )
                )
                geom = lt.route.geometry or []
                a, b = lt.from_stop.place, v.stop.place
                if len(geom) < 2 and None not in (a.lat, a.lon, b.lat, b.lon):
                    geom = [[a.lon, a.lat], [b.lon, b.lat]]
                if len(geom) >= 2:
                    # Time each vertex by cumulative distance along the line.
                    seg = [0.0]
                    for p, q in zip(geom, geom[1:]):
                        seg.append(seg[-1] + ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5)
                    total = seg[-1] or 1.0
                    t0, t1 = trace.minutes(lt.depart), trace.minutes(lt.arrive)
                    pts = [[round(p[0], 6), round(p[1], 6), round(t0 + (t1 - t0) * s / total, 3)] for p, s in zip(geom, seg)]
                    path.append(PathSegment(mode=lt.leg.mode, day_index=d.day.index, from_stop=lt.from_stop.id, to_stop=v.stop.id, points=pts))
            if v.waited_min > 0:
                timeline.append(
                    TimelineEvent(
                        kind="wait", day_index=d.day.index, stop_id=v.stop.id, stop_name=v.stop.name,
                        start=v.start - dt.timedelta(minutes=v.waited_min), end=v.start,
                        t0=trace.minutes(v.start) - v.waited_min, t1=trace.minutes(v.start),
                        lat=v.stop.place.lat, lon=v.stop.place.lon,
                        meters=Meters(spend_pp=spent_by(v.start), budget_pp=budget, walk_km_today=round(walk, 1),
                                      awake_h=round((v.start - d.wake).total_seconds() / 3600, 1), rain_risk_outdoor_h=round(rain_total, 1)),
                        note="Waiting for it to open",
                    )
                )
            walk += v.walk_km
            rain_total += _rain_hours(trace, v)
            timeline.append(
                TimelineEvent(
                    kind="visit", day_index=d.day.index, stop_id=v.stop.id, stop_name=v.stop.name,
                    start=v.start, end=v.end, t0=trace.minutes(v.start), t1=trace.minutes(v.end),
                    lat=v.stop.place.lat, lon=v.stop.place.lon,
                    meters=Meters(spend_pp=spent_by(v.start), budget_pp=budget, walk_km_today=round(walk, 1),
                                  awake_h=round((v.start - d.wake).total_seconds() / 3600, 1), rain_risk_outdoor_h=round(rain_total, 1)),
                )
            )
            stops.append(
                StopTiming(stop_id=v.stop.id, day_index=d.day.index, name=v.stop.name, arrive=v.arrive, start=v.start,
                           end=v.end, lat=v.stop.place.lat, lon=v.stop.place.lon)
            )
    timeline.sort(key=lambda e: e.t0)

    # Sun table per day (sky tint) ------------------------------------------
    sun: list[SunDay] = []
    for d in trace.days:
        c = _day_center(trace, d.day.index)
        if c is None:
            sun.append(SunDay(day_index=d.day.index, date=d.day.date, sunrise=None, sunset=None, dawn=None, dusk=None))
            continue
        st = sun_times(d.day.date, c[0], c[1], plan.tz_offset_min)
        sun.append(SunDay(day_index=d.day.index, date=d.day.date, **st))

    total_pp = round(sum(e.amount_pp for e in spend_events), 2)
    return RehearsalResult(
        plan_id=plan.id,
        plan_version=plan.version,
        score=reality_score(breakpoints),
        confidence=data_confidence(plan),
        counts=counts(breakpoints),
        breakpoints=breakpoints,
        timeline=timeline,
        stops=stops,
        path=path,
        sun=sun,
        trip_start=trace.trip_start,
        trip_end=trace.trip_end,
        spend_pp={t.id: total_pp for t in plan.effective_travellers()},
        elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
    )
