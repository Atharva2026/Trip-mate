import datetime as dt

import pytest

from services.engine.hours import HoursParseError, OpeningHours, try_parse
from services.engine.models import Breakpoint, Day, Leg, Place, Plan, Stop, StopFlags, World
from services.engine.rehearse import rehearse
from services.engine.rules import fmt_inr
from services.engine.score import reality_score
from services.engine.sun import sun_times

SAT = dt.date(2026, 12, 12)  # a Saturday
MON = dt.date(2026, 12, 14)


class TestOpeningHours:
    def test_split_day(self):
        oh = OpeningHours.parse("Mo-Su 06:00-12:30,17:00-20:00")
        assert oh.is_open(dt.datetime(2026, 12, 12, 9, 0))
        assert not oh.is_open(dt.datetime(2026, 12, 12, 15, 10))
        assert oh.next_open(dt.datetime(2026, 12, 12, 15, 10), within=dt.timedelta(hours=3)) == dt.datetime(2026, 12, 12, 17, 0)

    def test_closed_day_and_override(self):
        oh = OpeningHours.parse("Mo-Su 09:00-17:00; Mo off")
        assert oh.closed_all_day(MON)
        assert not oh.closed_all_day(SAT)

    def test_past_midnight(self):
        oh = OpeningHours.parse("Fr-Sa 18:00-02:00")
        assert oh.is_open(dt.datetime(2026, 12, 13, 1, 0))  # Saturday night into Sunday
        assert not oh.is_open(dt.datetime(2026, 12, 13, 3, 0))

    def test_always(self):
        assert OpeningHours.parse("24/7").is_open(dt.datetime(2026, 1, 1, 3, 0))

    def test_public_holiday_rule_ignored(self):
        assert OpeningHours.parse("Mo-Fr 10:00-18:00; PH off").is_open(dt.datetime(2026, 12, 14, 11))

    @pytest.mark.parametrize("bad", ["", "sunrise-sunset", "Mo-Xx 10:00-12:00", "Mo 25:00-26:00", "open daily"])
    def test_unsupported_is_rejected(self, bad):
        with pytest.raises(HoursParseError):
            OpeningHours.parse(bad)
        assert try_parse(bad) is None


def test_sun_times_are_plausible():
    t = sun_times(dt.date(2026, 6, 21), 28.6139, 77.2090)  # Delhi, solstice
    assert dt.time(5, 15) <= t["sunrise"].time() <= dt.time(5, 30)
    assert dt.time(19, 15) <= t["sunset"].time() <= dt.time(19, 30)
    g = sun_times(dt.date(2026, 12, 13), 14.52, 74.32)  # Gokarna, December
    assert dt.time(17, 55) <= g["sunset"].time() <= dt.time(18, 15)


def test_score_formula():
    def bp(sev):
        return Breakpoint(id=sev, rule_id="x", severity=sev, title="", message="", day_index=0,
                          sim_time=dt.datetime(2026, 1, 1), t=0)

    assert reality_score([]) == 100
    assert reality_score([bp("red"), bp("amber"), bp("tip")]) == 100 - 25 - 8 - 2
    assert reality_score([bp("red")] * 5) == 0


def test_fmt_inr_uses_indian_grouping():
    assert fmt_inr(6000) == "₹6,000"
    assert fmt_inr(120000) == "₹1,20,000"
    assert fmt_inr(-800) == "-₹800"


def _plan(stops, legs, date=SAT, budget=None):
    return Plan(id="t", title="t", days=[Day(index=0, date=date, wake_time="07:00", stops=stops, legs=legs)], budget_pp=budget)


def _stop(sid, t, name, lat, lon, dur=60, cost=0, cat="sight", hours=None, **flags):
    return Stop(id=sid, name=name, category=cat, planned_start=t, duration_min=dur, cost_pp=cost,
                place=Place(name=name, lat=lat, lon=lon, opening_hours=hours), flags=StopFlags(**flags))


def test_closed_on_weekly_off_day():
    plan = _plan([
        _stop("a", "09:00", "Hotel", 15.0, 74.0, cat="transit"),
        _stop("b", "15:10", "Museum", 15.001, 74.001, hours="Tu-Su 10:00-17:00; Mo off"),
    ], [Leg(mode="walk")], date=MON)
    res = rehearse(plan)
    bp = [b for b in res.breakpoints if b.rule_id == "closed_on_arrival"]
    assert len(bp) == 1
    assert bp[0].message == "Closed on Mondays. You arrive Monday 3:10 pm."
    assert bp[0].severity == "red"


def test_waits_for_opening_within_an_hour():
    plan = _plan([
        _stop("a", "08:00", "Hotel", 15.0, 74.0, dur=10, cat="transit"),
        _stop("b", None, "Fort", 15.001, 74.001, hours="Mo-Su 08:30-17:00"),
    ], [Leg(mode="walk")])
    res = rehearse(plan)
    fort = next(s for s in res.stops if s.stop_id == "b")
    assert fort.start == dt.datetime(2026, 12, 12, 8, 30)
    assert not [b for b in res.breakpoints if b.rule_id == "closed_on_arrival"]


def test_impossible_leg_uses_road_factor_and_buffer():
    # ~50 km apart; plan claims 30 minutes by cab on a ghat road.
    plan = _plan([
        _stop("a", "08:00", "Town", 14.53, 74.32, dur=30, cat="transit"),
        _stop("b", "09:00", "Caves", 14.59, 74.57),
    ], [Leg(mode="cab", road_type="ghat", planned_minutes=30)])
    res = rehearse(plan)
    bp = next(b for b in res.breakpoints if b.rule_id == "impossible_leg")
    assert bp.title.startswith("Ghat road:")
    assert any(e.kind == "route" and "ghat road x1.6" in e.label for e in bp.evidence)


def test_missed_departure_and_budget():
    plan = _plan([
        _stop("a", "18:00", "Cafe", 15.0, 74.0, dur=40, cost=500, cat="meal"),
        _stop("b", None, "Bus stand", 15.001, 74.001, dur=10, cat="transit"),
        _stop("c", None, "Home", 15.5, 74.5, dur=0, cost=900, cat="transit"),
    ], [Leg(mode="walk"), Leg(mode="bus", fixed_departure="18:30")], budget=1000)
    res = rehearse(plan)
    rules = {b.rule_id for b in res.reds()}
    assert {"missed_departure", "over_budget"} <= rules


def test_unknown_data_is_never_silently_verified():
    plan = _plan([_stop("a", "09:00", "Mystery temple", None, None, cat="temple", cost=None)], [])
    res = rehearse(plan)
    tip = next(b for b in res.breakpoints if b.rule_id == "unverified")
    assert "location" in tip.message and "opening hours" in tip.message and "price" in tip.message
    assert res.confidence == 0.0


def test_rehearsal_has_playback_data(gokarna):
    plan, world = gokarna
    res = rehearse(plan, world)
    assert res.path and all(len(p) == 3 for seg in res.path for p in seg.points)
    ts = [e.t0 for e in res.timeline]
    assert ts == sorted(ts)
    assert len(res.sun) == len(plan.days) and all(s.sunset for s in res.sun)
    assert res.elapsed_ms < 2000  # blueprint target: under 2 s for a 3-day plan
