"""Hypothesis property tests: invariants that must hold for any plan."""

import datetime as dt

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from services.engine.hours import OpeningHours
from services.engine.models import Day, Leg, Place, Plan, Stop, StopFlags, Traveller
from services.engine.rehearse import rehearse
from services.engine.repair import fixes_for
from services.engine.score import WEIGHTS

CATS = ["sight", "temple", "beach", "meal", "museum", "viewpoint", "trek", "transit"]
HOURS = [None, "24/7", "Mo-Su 06:00-12:30,17:00-20:00", "Tu-Su 09:00-17:00; Mo off", "Mo-Su 10:00-16:00", "garbage"]
MODES = ["walk", "cab", "bus", "car"]


@st.composite
def plans(draw):
    n_days = draw(st.integers(1, 3))
    days = []
    sid = 0
    for di in range(n_days):
        n = draw(st.integers(1, 6))
        stops = []
        t = draw(st.integers(5 * 60, 10 * 60))
        for _ in range(n):
            sid += 1
            has_time = draw(st.booleans())
            stops.append(Stop(
                id=f"s{sid}",
                name=f"Stop {sid}",
                category=draw(st.sampled_from(CATS)),
                planned_start=f"{t // 60:02d}:{t % 60:02d}" if has_time and t < 23 * 60 else None,
                duration_min=draw(st.integers(0, 180)),
                cost_pp=draw(st.one_of(st.none(), st.floats(0, 3000))),
                place=Place(
                    name=f"Stop {sid}",
                    lat=draw(st.floats(14.4, 14.7)),
                    lon=draw(st.floats(74.2, 74.6)),
                    opening_hours=draw(st.sampled_from(HOURS)),
                    road_type=draw(st.sampled_from([None, "ghat", "city", "highway"])),
                ),
                flags=StopFlags(
                    outdoor=draw(st.booleans()),
                    sun=draw(st.sampled_from([None, None, "sunset", "sunrise"])),
                    booking_needed=draw(st.booleans()),
                ),
            ))
            t += draw(st.integers(20, 240))
        legs = [Leg(mode=draw(st.sampled_from(MODES)), planned_minutes=draw(st.one_of(st.none(), st.integers(5, 120))))
                for _ in range(max(0, n - 1))]
        days.append(Day(index=di, date=dt.date(2026, 12, 12) + dt.timedelta(days=di), stops=stops, legs=legs))
    caps = draw(st.lists(st.one_of(st.none(), st.floats(500, 20000)), max_size=3))
    travellers = [Traveller(id=f"t{i}", name=f"T{i}", budget_cap=c) for i, c in enumerate(caps)]
    return Plan(id="p", title="prop", days=days, travellers=travellers)


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(plans())
def test_score_matches_formula_and_bounds(plan):
    res = rehearse(plan)
    expected = max(0, 100 - sum(WEIGHTS[b.severity] for b in res.breakpoints))
    assert res.score == expected
    assert 0 <= res.score <= 100
    assert 0.0 <= res.confidence <= 1.0
    assert res.counts["red"] + res.counts["amber"] + res.counts["tip"] == len(res.breakpoints)


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(plans())
def test_timeline_is_causal(plan):
    res = rehearse(plan)
    by_day: dict[int, list] = {}
    for s in res.stops:
        assert s.start >= s.arrive  # never start before arriving
        assert s.end >= s.start
        by_day.setdefault(s.day_index, []).append(s)
    for stops in by_day.values():
        for a, b in zip(stops, stops[1:]):
            assert b.arrive >= a.end  # travel takes non-negative time
    for e in res.timeline:
        assert e.t1 >= e.t0
    ids = [b.id for b in res.breakpoints]
    assert len(ids) == len(set(ids))


@settings(max_examples=150, deadline=None)
@given(plans())
def test_rehearsal_is_deterministic(plan):
    a, b = rehearse(plan), rehearse(plan)
    assert [x.id for x in a.breakpoints] == [x.id for x in b.breakpoints]
    assert a.score == b.score


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(plans())
def test_fixes_never_add_a_red_breakpoint(plan):
    base = rehearse(plan)
    old = {b.id for b in base.reds()}
    for bp in base.reds()[:2]:
        for f in fixes_for(plan, __import__("services.engine.models", fromlist=["World"]).World(), base, bp):
            assert bp.id not in {x.id for x in f.result.breakpoints}
            assert {x.id for x in f.result.reds()} <= old


@given(st.integers(0, 23), st.integers(0, 59), st.integers(1, 23 * 60))
def test_hours_span_contains_its_inside(h, m, length):
    start = h * 60 + m
    end = start + length
    raw = f"Mo-Su {start // 60:02d}:{start % 60:02d}-{(end // 60) % 24:02d}:{end % 60:02d}"
    oh = OpeningHours.parse(raw)
    t = dt.datetime(2026, 12, 12) + dt.timedelta(minutes=start + length // 2)
    assert oh.is_open(t)
