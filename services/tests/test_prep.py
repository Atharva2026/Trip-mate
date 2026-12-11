"""Leave-by times, the before-you-go checklist and rain plans."""

import datetime as dt

from services.agents.live import replan
from services.agents.rainplan import rain_plans
from services.engine.cli import load
from services.engine.models import HourWeather
from services.engine.prep import checklist
from services.engine.rehearse import rehearse
from services.engine.slack import HARD, STEP_MIN, leave_by


def _hard(res, day_index):
    return {(b.rule_id, b.stop_id) for b in res.breakpoints if b.rule_id in HARD and b.day_index == day_index}


def test_leave_by_is_the_last_safe_moment():
    plan, world = load("samples/hampi.json")
    lb = leave_by(plan, world)
    day = plan.days[0]
    lotus = next(s for s in day.stops if s.name == "Lotus Mahal")
    got = lb[lotus.id]
    assert "sunset" in got["because"]["reason"]
    base = _hard(rehearse(plan, world), day.index)

    def with_extra(m):
        p = plan.model_copy(deep=True)
        next(s for s in p.days[0].stops if s.id == lotus.id).duration_min += m
        return _hard(rehearse(p, world), day.index)

    assert with_extra(got["slack_min"]) <= base  # leaving at the leave-by time breaks nothing new
    assert with_extra(got["slack_min"] + STEP_MIN) - base  # a little later does
    end = next(t.end for t in rehearse(plan, world).stops if t.stop_id == lotus.id)
    assert dt.datetime.fromisoformat(got["leave_by"]) == end + dt.timedelta(minutes=got["slack_min"])
    # Nothing for the day's last stop or for waiting at a station.
    for d in plan.days:
        assert d.stops[-1].id not in lb
        assert not any(s.id in lb for s in d.stops if s.category == "transit")


def test_live_checkin_says_when_to_leave():
    plan, world = load("samples/hampi.json")
    day = plan.days[0]
    lotus = next(s for s in day.stops if s.name == "Lotus Mahal")
    at = dt.datetime.combine(day.date, dt.time(15, 40))
    out = replan(plan, world, lotus.place.lat, lotus.place.lon, at)
    assert out["leave_by"] and "sunset" in out["leave_by"]["because"]["reason"]
    assert out["leave_by"]["from"] == "Lotus Mahal"  # standing at the stop: the limit is on leaving it
    away = replan(plan, world, lotus.place.lat + 0.02, lotus.place.lon, at)
    assert away["leave_by"] is None or away["leave_by"]["from"] is None
    assert dt.datetime.fromisoformat(out["leave_by"]["leave_by"]) >= at


def test_checklist_is_specific_and_has_no_money():
    plan, world = load("samples/gokarna.json")
    items = checklist(plan, rehearse(plan, world), world, today=dt.date(2026, 12, 10))
    by = {i["id"].split(":")[1]: i for i in items}
    assert any(i["group"] == "book" and "bus" in i["text"].lower() for i in items)
    assert "Om Beach" in by["beach"]["detail"] and "Lunch" not in by["beach"]["detail"]
    assert "Mahabaleshwar Temple" in by["temple"]["detail"]
    assert all("₹" not in (i["text"] + (i["detail"] or "")) for i in items)
    assert len({i["id"] for i in items}) == len(items)
    # An overnight arrival gets no alarm; a far-off trip gets a forecast reminder.
    assert not any(i["id"].startswith("day:alarm-0") for i in items)
    far = checklist(plan, rehearse(plan, world), world, today=dt.date(2026, 11, 1))
    assert any(i["id"] == "day:forecast" for i in far)


def test_rain_plan_swaps_the_wet_stop_for_a_sheltered_one():
    plan, world = load("samples/gokarna.json")
    day = plan.days[2]
    for series in world.weather:
        for h, w in series.hours.items():
            if h.startswith(day.date.isoformat()):
                series.hours[h] = HourWeather(precip_prob=85, temp_c=w.temp_c)
    places = [
        {"name": "Shiva cave", "category": "cave", "lat": 14.525, "lon": 74.318, "duration_min": 60},
        {"name": "Old ruined temple", "category": "temple", "lat": 14.52, "lon": 74.32, "duration_min": 60,
         "description": "ruins of a 14th-century temple"},
        {"name": "Faraway museum", "category": "museum", "lat": 15.4, "lon": 74.0, "duration_min": 60},
        {"name": "Another beach", "category": "beach", "lat": 14.51, "lon": 74.33, "duration_min": 60},
    ]
    plans = {p["day_index"]: p for p in rain_plans(plan, world, places)}
    rp = plans[day.index]
    assert rp["alt"]["name"] == "Shiva cave"
    assert rp["forecast"] and "rain" in rp["forecast"]
    assert rp["stop_id"] in {s.id for s in day.stops if s.flags.outdoor}
    assert not any(p["severity"] == "red" for p in rp["new_problems"])
    swapped = next(d for d in rp["doc"]["days"] if d["index"] == day.index)
    names = [s["name"] for s in swapped["stops"]]
    assert "Shiva cave" in names and len(swapped["legs"]) == len(names) - 1
    old = next(s for s in day.stops if s.id == rp["stop_id"])
    assert old.name not in names  # the wet stop is gone


def test_leave_by_never_outlasts_closing_time():
    plan, world = load("samples/hampi.json")
    lotus = next(s for s in plan.days[0].stops if s.name == "Lotus Mahal")
    at = dt.datetime.combine(plan.days[0].date, dt.time(16, 5))
    out = replan(plan, world, lotus.place.lat, lotus.place.lon, at)["leave_by"]
    assert out["from"] == "Lotus Mahal" and "closes at 5:30 pm" in out["because"]["reason"]
    assert out["leave_by"].endswith("17:30:00") and out["spare_min"] == 85
