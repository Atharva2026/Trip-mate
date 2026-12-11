"""Comparing plans, learning from real trips and swapping days around rain."""

import datetime as dt
import json

from services.engine.cli import load
from services.engine.compare import compare
from services.engine.dayswap import day_swaps, wet_hours
from services.engine.learn import MIN_LEGS, aggregate, review
from services.engine.models import HourWeather, LearnedFactor
from services.engine.rehearse import rehearse
from services.engine.repair import fix_all


def _rain(world, date, hours, prob=85):
    for series in world.weather:
        for h in hours:
            series.hours[f"{date}T{h:02d}:00"] = HourWeather(precip_prob=prob, temp_c=27)


def test_day_swap_moves_a_wet_stop_to_a_drier_day():
    plan, world = load("samples/pondicherry.json")
    assert day_swaps(plan, world) == []  # no rain in the forecast: nothing to offer
    _rain(world, plan.days[0].date, range(12, 19))
    base = rehearse(plan, world)
    swaps = day_swaps(plan, world, base)
    assert swaps, "a drier arrangement exists"
    best = swaps[0]
    assert best["title"].startswith("Move Promenade Beach to Day 2")
    assert best["wet_after_h"] < best["wet_before_h"] and "Promenade Beach" in best["why"]
    from services.engine.models import Plan

    res = rehearse(Plan.model_validate(best["doc"]), world)
    assert sum(wet_hours(res).values()) == best["wet_after_h"]
    assert not {(b.rule_id, b.stop_id) for b in res.breakpoints if b.severity == "red"} - {
        (b.rule_id, b.stop_id) for b in base.breakpoints if b.severity == "red"}


def test_day_swap_never_moves_events_or_sun_moments():
    plan, world = load("samples/rishikesh.json")
    _rain(world, plan.days[0].date, range(12, 19))
    for s in day_swaps(plan, world):
        assert "Ganga Aarti" not in s["title"]


def test_compare_names_the_safer_plan_without_money():
    plan, world = load("samples/gokarna.json")
    fixed = fix_all(plan, world)
    out = compare(plan, rehearse(plan, world), fixed.plan, fixed.result)
    assert out["b"]["score"] > out["a"]["score"]
    assert out["verdict"][0].startswith("Plan B is more likely to work")
    assert any(v.startswith("Only plan A breaks") for v in out["verdict"])
    assert "₹" not in json.dumps(out)
    assert out["shared"] and len(out["a"]["days"]) == len(plan.days)


def _checkins(plan, res, late_by):
    """Check in on arrival at every stop of Day 1, running ``late_by`` minutes more late at each."""
    day = plan.days[0]
    timing = {s.stop_id: s for s in res.stops}
    out, drift = [], 0
    for s in day.stops:
        drift += late_by
        at = timing[s.id].arrive + dt.timedelta(minutes=drift)
        out.append({"lat": s.place.lat + 0.0005, "lon": s.place.lon, "at": at.isoformat()})
    return out


def test_review_measures_legs_from_checkins():
    plan, world = load("samples/hampi.json")
    res = rehearse(plan, world)
    rv = review(plan, world, res, _checkins(plan, res, 10))
    assert [s["name"] for s in rv["stops"]][:3] == [s.name for s in plan.days[0].stops][:3]
    assert rv["stops"][1]["vs_rehearsal_min"] == 20
    assert rv["legs"], "cab legs between checked-in stops are measured"
    for leg in rv["legs"]:
        assert leg["actual_min"] == leg["rehearsed_min"] + 10
        assert "lat" not in leg and "at" not in leg  # nothing that says where or when
    # Check-ins nowhere near a stop teach nothing.
    far = [{**c, "lat": c["lat"] + 0.1} for c in _checkins(plan, res, 10)]
    assert review(plan, world, res, far) == {"stops": [], "legs": []}


def test_learned_factors_need_enough_trips_and_change_the_rehearsal():
    rows = [{"plan_id": "p1", "bucket": "local", "routing_min": 20, "net_min": 30}] * (MIN_LEGS - 1)
    assert aggregate(rows) == {}
    rows += [{"plan_id": "p2", "bucket": "local", "routing_min": 20, "net_min": 30}]
    got = aggregate(rows)["local"]
    assert 1.0 < got.factor < 1.5 and got.trips == 2  # pulled towards the default until more trips agree

    plan, world = load("samples/hampi.json")
    base = rehearse(plan, world)
    world.learned = {"local": LearnedFactor(factor=1.5, legs=8, trips=3)}
    slow = rehearse(plan, world)
    assert slow.stops[-1].arrive > base.stops[-1].arrive
    from services.engine.travel import leg_time

    d = plan.days[0]
    k = next(k for k in range(len(d.stops) - 1) if d.leg(k).mode == "cab" and not d.leg(k).road_type)
    _, _, ev = leg_time(d.stops[k].place, d.stops[k + 1].place, d.leg(k), world, dt.datetime(2026, 12, 19, 9))
    assert "measured on 3 real trips" in ev[0].label
