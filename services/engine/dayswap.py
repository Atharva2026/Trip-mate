"""Swap days around bad weather: when rain is forecast while you'd be outdoors,
try trading the sightseeing of two days and keep the swap only if the
rehearsal says it's drier and nothing new breaks.

Arrivals, departures and stays at the start or end of a day stay where they
are; only what lies between them moves.
"""

from __future__ import annotations

from itertools import combinations

from .models import Day, Plan, RehearsalResult, World
from .rehearse import rehearse

ANCHOR = {"transit", "stay"}
MIN_SAVED_H = 0.5
MAX_DROP = 5


def wet_hours(res: RehearsalResult) -> dict[int, float]:
    """Hours outdoors under a likely-rain forecast, per day (from the rehearsal's running meter)."""
    last: dict[int, float] = {}
    for e in res.timeline:
        if e.kind == "visit":
            last[e.day_index] = e.meters.rain_risk_outdoor_h
    out, prev = {}, 0.0
    for i in sorted(last):
        out[i] = round(last[i] - prev, 1)
        prev = last[i]
    return out


def _split(day: Day) -> tuple[int, int] | None:
    """(lead, trail): anchored stops at the start and end. None if the middle can't move."""
    n = len(day.stops)
    lead = 0
    while lead < n and day.stops[lead].category in ANCHOR:
        lead += 1
    trail = 0
    while trail < n - lead and day.stops[n - 1 - trail].category in ANCHOR:
        trail += 1
    middle = day.stops[lead:n - trail]
    if not middle or any(s.category == "stay" for s in middle):
        return None
    return lead, trail


def _with_middle(host: Day, guest: Day, hs: tuple[int, int], gs: tuple[int, int]) -> Day:
    """``host``'s anchors around ``guest``'s middle."""
    n, m = len(host.stops), len(guest.stops)
    hl, ht = hs
    gl, gt = gs
    stops = host.stops[:hl] + guest.stops[gl:m - gt] + host.stops[n - ht:]
    hlegs = [host.leg(k) for k in range(n - 1)]
    glegs = [guest.leg(k) for k in range(m - 1)]
    legs = hlegs[:max(hl - 1, 0)]
    if hl:
        legs.append(hlegs[hl - 1].model_copy(update={"planned_minutes": None}))
    legs += glegs[gl:m - gt - 1]
    if ht:
        legs.append(hlegs[n - ht - 1].model_copy(update={"planned_minutes": None}))
        legs += hlegs[n - ht:]
    out = host.model_copy(deep=True)
    out.stops = [s.model_copy(deep=True) for s in stops]
    out.legs = [lg.model_copy(deep=True) for lg in legs]
    if not hl:  # the day starts with the guest's sightseeing: keep its wake-up time
        out.wake_time = guest.wake_time
    return out


def _reds(res: RehearsalResult) -> set:
    return {(b.rule_id, b.stop_id) for b in res.breakpoints if b.severity == "red"}


def _after_dark(plan: Plan, res: RehearsalResult) -> bool:
    """Would an outdoor sight now start after sunset (sun-moment stops aside)?"""
    sunset = {s.day_index: s.sunset for s in res.sun}
    stops = {s.id: s for d in plan.days for s in d.stops}
    for t in res.stops:
        s = stops.get(t.stop_id)
        if s and s.flags.outdoor and s.flags.sun is None and not s.flags.meal and sunset.get(t.day_index) and t.start > sunset[t.day_index]:
            return True
    return False


def _wettest(res: RehearsalResult, stop_id: str | None = None) -> str | None:
    """The rain warning behind the change: the moved stop's, else the first in the trip."""
    rain = [b for b in res.breakpoints if b.rule_id == "rain_risk"]
    first = next((b for b in rain if b.stop_id == stop_id), None) or (rain[0] if rain else None)
    return f"Day {first.day_index + 1}: {first.message}" if first else None


MOVABLE_SKIP = {"transit", "stay", "meal", "event"}  # events happen at their own time
MAX_NEW = 1  # new (amber) problems a change may bring


def _movable(stop) -> bool:
    return stop.category not in MOVABLE_SKIP and stop.flags.sun is None and not stop.flags.meal


def _exchange(plan: Plan, a_id: str, b_id: str) -> Plan:
    """Trade two stops between days; each takes the other's slot and start time."""
    p = plan.model_copy(deep=True)
    where = {s.id: (d, i) for d in p.days for i, s in enumerate(d.stops)}
    (da, ia), (db, ib) = where[a_id], where[b_id]
    sa, sb = da.stops[ia], db.stops[ib]
    sa.planned_start, sb.planned_start = sb.planned_start, sa.planned_start
    da.stops[ia], db.stops[ib] = sb, sa
    for d, i in ((da, ia), (db, ib)):
        for k in (i - 1, i):
            if 0 <= k < len(d.legs):
                d.legs[k].planned_minutes = None
    return p


def _candidates(plan: Plan, wet_stops: list[str], splits: dict):
    """(kind, title, plan) options: whole-day swaps, trading a wet stop, moving a wet stop."""
    from .operators import move_to_day

    days = {d.index: d for d in plan.days}
    stop_day = {s.id: d.index for d in plan.days for s in d.stops}
    names = {s.id: s.name for d in plan.days for s in d.stops}
    wet_days = {stop_day[w] for w in wet_stops}
    for a, b in combinations(plan.days, 2):
        if splits[a.index] and splits[b.index] and (a.index in wet_days or b.index in wet_days):
            p = plan.model_copy(deep=True)
            new = {d.index: d for d in p.days}
            new[a.index] = _with_middle(a, b, splits[a.index], splits[b.index])
            new[b.index] = _with_middle(b, a, splits[b.index], splits[a.index])
            p.days = [new[d.index] for d in plan.days]
            yield "days", f"Swap what you see on Day {a.index + 1} and Day {b.index + 1}", p, None
    for w in wet_stops:
        for d in plan.days:
            if d.index == stop_day[w]:
                continue
            for s in d.stops:
                if _movable(s):
                    yield ("trade", f"Swap {names[w]} (Day {stop_day[w] + 1}) with {s.name} (Day {d.index + 1})",
                           _exchange(plan, w, s.id), w)
            if any(s.name == names[w] for s in d.stops):
                continue  # already there that day
            for pos in range(1, len(d.stops) + 1):
                after = d.stops[pos - 1].name
                yield ("move", f"Move {names[w]} to Day {d.index + 1}, after {after}", move_to_day(plan, w, d.index, pos), w)


def day_swaps(plan: Plan, world: World, base: RehearsalResult | None = None, limit: int = 3) -> list[dict]:
    """Rehearsed rearrangements across days that keep you drier, best first. Empty when no rain is forecast."""
    base = base or rehearse(plan, world)
    wet = wet_hours(base)
    if not any(h > 0 for h in wet.values()):
        return []
    before = sum(wet.values())
    reds = _reds(base)
    known = {(y.rule_id, y.stop_id) for y in base.breakpoints}
    wet_stops = list(dict.fromkeys(b.stop_id for b in base.breakpoints if b.rule_id == "rain_risk" and b.stop_id))
    stops = {s.id: s for d in plan.days for s in d.stops}
    wet_stops = [w for w in wet_stops if w in stops and _movable(stops[w])]
    splits = {d.index: _split(d) for d in plan.days}
    out, seen = [], set()
    rank = {"move": 0, "trade": 1, "days": 2}
    for kind, title, p, moved in _candidates(plan, wet_stops, splits):
        res = rehearse(p, world)
        after = sum(wet_hours(res).values())
        if before - after < MIN_SAVED_H or _reds(res) - reds or res.score < base.score - MAX_DROP:
            continue
        if _after_dark(p, res):
            continue
        fresh = [x for x in res.breakpoints if x.severity != "tip" and x.rule_id != "rain_risk" and (x.rule_id, x.stop_id) not in known]
        if len(fresh) > MAX_NEW:
            continue
        out.append({
            "kind": kind, "title": title, "why": _wettest(base, moved),
            "wet_before_h": round(before, 1), "wet_after_h": round(after, 1),
            "score_before": base.score, "score_after": res.score,
            "new_problems": [{"title": x.title, "severity": x.severity, "message": x.message} for x in fresh],
            "doc": p.model_dump(mode="json"), "_rank": rank[kind], "_key": moved or kind,
        })
    out.sort(key=lambda s: (bool(s["new_problems"]), s["wet_after_h"], -s["score_after"], s["_rank"]))
    best = []
    for s in out:
        key = s.pop("_key")  # one placement per stop is enough
        s.pop("_rank")
        if key in seen:
            continue
        seen.add(key)
        best.append(s)
        if len(best) == limit:
            break
    return best
