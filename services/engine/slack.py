"""Leave-by times: how long you can linger at each stop before something later breaks.

For each stop we stretch its visit and re-rehearse the day, looking for the
first new red problem (a missed train, sunset or closing time). The latest
departure that breaks nothing new is the stop's "leave by" time.
"""

from __future__ import annotations

import datetime as dt
import re

from .hours import fmt_clock, try_parse
from .models import Plan, World
from .rehearse import rehearse

HARD = {"missed_departure", "missed_sun", "closed_on_arrival"}  # things that can't be made up later
HORIZON_MIN = 240  # beyond four hours of slack, there's no limit worth showing
STEP_MIN = 5


def _reds(res, day_index: int) -> dict[tuple[str, str | None], object]:
    return {(b.rule_id, b.stop_id): b for b in res.breakpoints if b.rule_id in HARD and b.day_index == day_index}


def reason(b) -> str:
    """What goes wrong if you stay longer, as the end of "Leave by 4:40 pm, or ..."."""
    name = b.stop_name or "the next stop"
    if b.rule_id == "missed_sun":
        if name.lower().startswith(("sunset", "sunrise")):
            return f"you miss the {name[0].lower()}{name[1:]}"
        return f"you miss the light at {name}"
    if b.rule_id == "closed_on_arrival":
        return f"{name} is closed when you get there"
    m = re.match(r"Last (.+?) leaves (.+?);", b.message or "")
    if m:  # a timetabled leg out of this stop
        return f"you miss the {m.group(1)} ({m.group(2)})"
    return f"you miss {name}"


def _day_plan(plan: Plan, day_index: int) -> Plan:
    p = plan.model_copy(deep=True)
    p.days = [d for d in p.days if d.index == day_index]
    return p


def _lingerable(day, i: int) -> bool:
    s = day.stops[i]
    if i == len(day.stops) - 1 or s.category == "stay":
        return False
    # Lingering at a station helps nobody, except "You are here" in live mode.
    return s.category != "transit" or s.id.startswith("live-")


def leave_by(plan: Plan, world: World | None = None, only: set[str] | None = None) -> dict[str, dict]:
    """Map stop id -> {"leave_by", "slack_min", "because": {title, stop_name, message}} for stops with a limit."""
    world = world or World()
    out: dict[str, dict] = {}
    for day in plan.days:
        sub = _day_plan(plan, day.index)
        base = rehearse(sub, world)
        base_reds = _reds(base, day.index)
        ends = {s.stop_id: s.end for s in base.stops}
        starts = {s.stop_id: s.start for s in base.stops}
        for i, stop in enumerate(day.stops):
            if (only and stop.id not in only) or not _lingerable(day, i) or stop.id not in ends:
                continue

            def new_red(extra: int):
                p = sub.model_copy(deep=True)
                p.days[0].stops[i].duration_min = stop.duration_min + extra
                res = rehearse(p, world)
                fresh = [b for k, b in _reds(res, day.index).items() if k not in base_reds]
                return min(fresh, key=lambda b: b.sim_time) if fresh else None

            closes = _closes(stop, starts.get(stop.id))
            worst = new_red(HORIZON_MIN)
            if worst is None:
                if closes and closes < ends[stop.id] + dt.timedelta(minutes=HORIZON_MIN):
                    out[stop.id] = _closing(stop, closes, ends[stop.id])
                continue
            lo, hi, why = 0, HORIZON_MIN, worst
            while hi - lo > STEP_MIN:
                mid = (lo + hi) // 2 // STEP_MIN * STEP_MIN or STEP_MIN
                if mid <= lo:
                    break
                b = new_red(mid)
                if b is None:
                    lo = mid
                else:
                    hi, why = mid, b
            leave = ends[stop.id] + dt.timedelta(minutes=lo)
            if closes and closes < leave:
                out[stop.id] = _closing(stop, closes, ends[stop.id])
                continue
            out[stop.id] = {
                "leave_by": leave.isoformat(),
                "slack_min": lo,
                "because": {"title": why.title, "stop_name": why.stop_name, "reason": reason(why)},
            }
    return out


def _closes(stop, start: dt.datetime | None) -> dt.datetime | None:
    """When the place you're in closes, if it's open when you get there."""
    hours = try_parse(stop.place.opening_hours)
    if not hours or not start:
        return None
    for a, b in hours.spans_on(start.date()):
        if a <= start < b:
            return b
    return None


def _closing(stop, closes: dt.datetime, end: dt.datetime) -> dict:
    return {
        "leave_by": closes.isoformat(),
        "slack_min": round((closes - end).total_seconds() / 60),
        "because": {"title": "Closing time", "stop_name": stop.name, "reason": f"{stop.name} closes at {fmt_clock(closes)}"},
    }
