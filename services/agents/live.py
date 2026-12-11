"""Live replanner: during the trip, re-rehearse the rest of the day from where
the group actually is, and propose verified fixes for anything that now breaks."""

from __future__ import annotations

import datetime as dt

from services.engine.models import Place, Plan, Stop, StopFlags, World, Leg, Evidence
from services.engine.rehearse import rehearse
from services.engine.slack import leave_by
from services.engine.repair import fix_all
from services.engine.travel import fmt_minutes, haversine_km
from services.engine.hours import fmt_clock


def replan(plan: Plan, world: World, lat: float, lon: float, at: dt.datetime) -> dict:
    base = rehearse(plan, world)
    day = next((d for d in plan.days if d.date == at.date()), None)
    if day is None:
        first = plan.days[0].date if plan.days else None
        return {"status": "not_today", "message": f"No day of this plan is on {at:%a %d %b}." +
                (f" The trip starts {first:%a %d %b}." if first else ""), "result": None}
    timing = {s.stop_id: s for s in base.stops if s.day_index == day.index}
    remaining = [s for s in day.stops if s.id in timing and timing[s.id].end > at]
    if not remaining:
        return {"status": "day_done", "message": "Everything planned today is behind you.", "result": None}
    nxt = remaining[0]
    # The next stop's planned start is when the plan expected you there.
    expected = timing[nxt.id].start
    p = plan.model_copy(deep=True)
    d = next(x for x in p.days if x.index == day.index)
    here = Stop(id=f"live-{at:%H%M}", name="You are here", category="transit", duration_min=0,
                planned_start=f"{at.hour:02d}:{at.minute:02d}",
                place=Place(name="You are here", lat=lat, lon=lon, resolved=True,
                            facts=[Evidence(kind="location", label=f"Check-in at {fmt_clock(at)}", source="your phone")]),
                flags=StopFlags(optional=False))
    keep = [s for s in d.stops if s.id in {r.id for r in remaining}]
    old_legs = {(d.stops[k].id, d.stops[k + 1].id): d.leg(k) for k in range(len(d.stops) - 1)}
    first_leg = old_legs.get((d.stops[d.stops.index(next(s for s in d.stops if s.id == keep[0].id)) - 1].id, keep[0].id)) \
        if d.stops.index(next(s for s in d.stops if s.id == keep[0].id)) > 0 else None
    legs = [(first_leg.model_copy(update={"planned_minutes": None}) if first_leg else Leg(mode="cab"))]
    if haversine_km(lat, lon, keep[0].place.lat or lat, keep[0].place.lon or lon) < 1.0:
        legs[0] = Leg(mode="walk")
    for k in range(len(keep) - 1):
        legs.append(old_legs.get((keep[k].id, keep[k + 1].id)) or Leg(mode="cab"))
    d.stops, d.legs = [here, *keep], legs
    d.wake_time = here.planned_start
    d.stay_cost_pp = 0
    p.days = [d]
    now_res = rehearse(p, world)
    # Standing at the next stop already? Then the limit is on leaving it, not this spot.
    at_stop = keep[0] if keep[0].place.lat is not None and haversine_km(lat, lon, keep[0].place.lat, keep[0].place.lon) < 0.25 else None
    limit_id = at_stop.id if at_stop else here.id
    limits = leave_by(p, world, only={limit_id})
    arrive = next((s.start for s in now_res.stops if s.stop_id == nxt.id), None)
    late = (arrive - expected).total_seconds() / 60 if arrive else 0
    out = fix_all(p, world)
    if abs(late) < 5:
        status, msg = "on_time", f"On time for {nxt.name}."
    elif late > 0:
        status, msg = "late", f"Running {fmt_minutes(late)} late for {nxt.name} (now {fmt_clock(arrive)})."
    else:
        status, msg = "early", f"{fmt_minutes(-late)} ahead of plan for {nxt.name}."
    return {
        "status": status,
        "message": msg,
        "late_min": round(late),
        "next_stop": {"id": nxt.id, "name": nxt.name, "arrive": arrive.isoformat() if arrive else None},
        "result": now_res.model_dump(mode="json"),
        # Latest you can leave (this spot, or the stop you're at) without breaking the rest of today.
        "leave_by": ({**limits[limit_id], "from": at_stop.name if at_stop else None,
                      "spare_min": round((dt.datetime.fromisoformat(limits[limit_id]["leave_by"]) - at).total_seconds() / 60)}
                     if limit_id in limits else None),
        "suggestions": [{"summary": a.summary, "score_before": a.score_before, "score_after": a.score_after, "diff": a.diff}
                        for a in out.applied],
        "fixed_result": out.result.model_dump(mode="json") if out.applied else None,
        "fixed_day": out.plan.days[0].model_dump(mode="json") if out.applied else None,
    }
