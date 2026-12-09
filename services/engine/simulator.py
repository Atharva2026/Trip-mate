"""Discrete-event simulation of a plan.

For each leg: departure = previous visit end (or the next scheduled departure),
arrival = departure + routing time x road factor + mode buffer.
For each stop: the visit starts at max(arrival, planned start, opening time if
it opens within the hour) and ends after its duration.

The simulator records a ``Trace``; the rules in ``rules.py`` read the trace and
emit breakpoints. Nothing here touches the network.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .hours import OpeningHours, try_parse
from .models import Day, Evidence, Leg, Plan, RouteInfo, Stop, World
from .travel import leg_time

WAIT_FOR_OPENING = dt.timedelta(minutes=60)

# Rough on-site walking speed (km/h) by category, for the fatigue meter.
ONSITE_WALK_KMH = {
    "beach": 1.6,
    "trek": 2.5,
    "fort": 1.5,
    "cave": 1.2,
    "sight": 1.0,
    "temple": 0.6,
    "museum": 0.8,
    "market": 1.2,
    "park": 1.5,
    "viewpoint": 0.6,
    "activity": 0.8,
}


def parse_hhmm(s: str | None) -> dt.time | None:
    if not s:
        return None
    try:
        h, m = s.strip().split(":")[:2]
        return dt.time(int(h) % 24, int(m))
    except (ValueError, AttributeError):
        return None


def at(date: dt.date, hhmm: str | None) -> dt.datetime | None:
    t = parse_hhmm(hhmm)
    return dt.datetime.combine(date, t) if t else None


@dataclass
class LegTrace:
    day_index: int
    index: int  # leg i joins stops[i] -> stops[i+1]
    from_stop: Stop
    to_stop: Stop
    leg: Leg
    ready: dt.datetime  # when the group is ready to leave
    depart: dt.datetime
    arrive: dt.datetime
    travel_min: float
    route: RouteInfo
    evidence: list[Evidence]
    missed_departure: dt.datetime | None = None  # the departure they missed, if no later one
    waited_for_departure: bool = False


@dataclass
class VisitTrace:
    day_index: int
    index: int
    stop: Stop
    arrive: dt.datetime
    start: dt.datetime
    end: dt.datetime
    planned_start: dt.datetime | None
    hours: OpeningHours | None
    waited_min: float = 0.0
    walk_km: float = 0.0


@dataclass
class DayTrace:
    day: Day
    wake: dt.datetime
    end: dt.datetime
    visits: list[VisitTrace] = field(default_factory=list)
    legs: list[LegTrace] = field(default_factory=list)
    walk_km: float = 0.0


@dataclass
class SpendEvent:
    at: dt.datetime
    amount_pp: float
    label: str
    day_index: int
    stop_id: str | None


@dataclass
class Trace:
    plan: Plan
    world: World
    days: list[DayTrace]
    spend: list[SpendEvent]
    trip_start: dt.datetime
    trip_end: dt.datetime

    def minutes(self, t: dt.datetime) -> float:
        return (t - self.trip_start).total_seconds() / 60.0


def _onsite_walk_km(stop: Stop, minutes: float) -> float:
    return ONSITE_WALK_KMH.get(stop.category, 0.4) * minutes / 60.0


def simulate(plan: Plan, world: World) -> Trace:
    days: list[DayTrace] = []
    spend: list[SpendEvent] = []
    for day in plan.days:
        wake = at(day.date, day.wake_time) or dt.datetime.combine(day.date, dt.time(7, 0))
        first_planned = at(day.date, day.stops[0].planned_start) if day.stops else None
        if first_planned and first_planned < wake:
            wake = first_planned
        dtrace = DayTrace(day=day, wake=wake, end=wake)
        if not day.stops:
            days.append(dtrace)
            continue
        clock = wake
        if day.stay_cost_pp:
            spend.append(SpendEvent(wake, day.stay_cost_pp, "Stay", day.index, None))
        prev_visit: VisitTrace | None = None
        for i, stop in enumerate(day.stops):
            planned = at(day.date, stop.planned_start)
            if planned and planned < wake - dt.timedelta(hours=6):
                planned += dt.timedelta(days=1)  # e.g. "00:30" after a late evening
            if prev_visit is None:
                arrive = planned or clock
            else:
                leg = day.leg(i - 1)
                ready = prev_visit.end
                depart = ready
                missed = None
                waited = False
                fixed = at(day.date, leg.fixed_departure)
                if fixed:
                    if ready <= fixed:
                        depart = fixed
                        waited = ready < fixed
                    else:
                        later = sorted(
                            t for t in (at(day.date, d) for d in leg.departures) if t and t >= ready
                        )
                        if later:
                            depart = later[0]
                            waited = True
                        else:
                            missed = fixed
                travel_min, route, ev = leg_time(prev_visit.stop.place, stop.place, leg, world, depart)
                arrive = depart + dt.timedelta(minutes=travel_min)
                ltrace = LegTrace(
                    day_index=day.index,
                    index=i - 1,
                    from_stop=prev_visit.stop,
                    to_stop=stop,
                    leg=leg,
                    ready=ready,
                    depart=depart,
                    arrive=arrive,
                    travel_min=travel_min,
                    route=route,
                    evidence=ev,
                    missed_departure=missed,
                    waited_for_departure=waited,
                )
                dtrace.legs.append(ltrace)
                if leg.mode == "walk":
                    dtrace.walk_km += route.km
                if leg.cost_pp:
                    spend.append(SpendEvent(depart, leg.cost_pp, f"{leg.mode} to {stop.name}", day.index, stop.id))
            start = max(arrive, planned) if planned else arrive
            hours = try_parse(stop.place.opening_hours)
            waited_min = 0.0
            if hours and not hours.is_open(start):
                nxt = hours.next_open(start, within=WAIT_FOR_OPENING)
                if nxt:
                    waited_min = (nxt - start).total_seconds() / 60
                    start = nxt
            end = start + dt.timedelta(minutes=stop.duration_min)
            walk = _onsite_walk_km(stop, stop.duration_min)
            dtrace.walk_km += walk
            visit = VisitTrace(
                day_index=day.index,
                index=i,
                stop=stop,
                arrive=arrive,
                start=start,
                end=end,
                planned_start=planned,
                hours=hours,
                waited_min=waited_min,
                walk_km=walk,
            )
            dtrace.visits.append(visit)
            if stop.cost_pp:
                spend.append(SpendEvent(start, stop.cost_pp, stop.name, day.index, stop.id))
            prev_visit = visit
            clock = end
        dtrace.end = clock
        days.append(dtrace)
    starts = [d.wake for d in days] or [dt.datetime.combine(plan.start_date or dt.date.today(), dt.time(7))]
    ends = [d.end for d in days] or starts
    return Trace(plan=plan, world=world, days=days, spend=spend, trip_start=min(starts), trip_end=max(ends))
