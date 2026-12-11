"""Build the hand-made sample plans in data/samples/ and snapshot their world data.

    python -m services.tools.build_samples            # plans only, keep existing snapshots
    python -m services.tools.build_samples --fetch    # also refresh OSRM routes and Open-Meteo weather

The snapshot (routes and weather) is stored inside each sample so rehearsals
are reproducible and tests never touch the network.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

from services.engine.models import Day, Evidence, Leg, Place, Plan, Stop, StopFlags, World, route_key
from services.tools import curated

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"


def P(name: str, lat: float, lon: float, **kw) -> Place:
    return Place(
        name=name,
        lat=lat,
        lon=lon,
        resolved=True,
        facts=[Evidence(kind="location", label=f"{name} ({lat:.4f}, {lon:.4f}), approximate", source="sample plan")],
        **kw,
    )


def stop(dest: dict, sid: str, t: str | None, name: str, dur: int, cost: float | None, *, cat: str | None = None,
         place: Place | None = None, flags: dict | None = None, ref: str | None = None) -> Stop:
    cp = curated.match_place(name, dest)
    pl = place or (curated.place_from_curated(cp) if cp else None)
    if pl is None:
        raise ValueError(f"no place for {name}")
    category = cat or (cp["category"] if cp else "sight")
    f = StopFlags(outdoor=bool(cp and cp.get("outdoor")), meal=category == "meal")
    if cp and cp.get("booking"):
        f.booking_needed = True
    for k, v in (flags or {}).items():
        setattr(f, k, v)
    if cost is None and cp and cp.get("entry_fee") is not None:
        cost = float(cp["entry_fee"])
    return Stop(id=sid, name=name, category=category, place=pl, planned_start=t, duration_min=dur, cost_pp=cost, flags=f, source_ref=ref)


def gokarna() -> tuple[Plan, list[dict]]:
    d = curated.destination_by_id("gokarna")
    home = P("Homestay near Kudle Beach", 14.5306, 74.3172)
    bus_fact = Evidence(kind="booking", label="Friday-night sleeper buses from Pune sell out; book ahead (verify on the operator's site)", source="TripMate curated layer (verify)")
    arrive = stop(d, "d1s1", "06:30", "Gokarna Bus Stand (overnight bus from Pune)", 30, 900, flags={"booking_needed": True, "optional": False})
    arrive.place.facts.append(bus_fact)
    days = [
        Day(index=0, date=dt.date(2026, 12, 12), wake_time="06:00", stay_cost_pp=600, stops=[
            arrive,
            stop(d, "d1s2", "07:30", "Breakfast at the homestay", 45, 150, cat="meal", place=home.model_copy()),
            stop(d, "d1s3", "09:00", "Gokarna Main Beach", 60, 0),
            stop(d, "d1s4", "10:30", "Kudle Beach", 120, 0),
            stop(d, "d1s5", "13:00", "Lunch at a Kudle Beach shack", 60, 250, cat="meal", place=P("Kudle Beach shack", 14.5290, 74.3150)),
            stop(d, "d1s6", "15:10", "Mahabaleshwar Temple", 60, 0),
            stop(d, "d1s7", "18:45", "Dinner at Prema Restaurant", 60, 300),
        ], legs=[Leg(mode="cab"), Leg(mode="cab"), Leg(mode="walk"), Leg(mode="walk"), Leg(mode="cab"), Leg(mode="walk")]),
        Day(index=1, date=dt.date(2026, 12, 13), wake_time="06:30", stay_cost_pp=600, stops=[
            stop(d, "d2s1", "07:00", "Breakfast at the homestay", 40, 150, cat="meal", place=home.model_copy()),
            stop(d, "d2s2", "08:50", "Yana Caves", 120, 0),
            stop(d, "d2s3", "11:30", "Vibhooti Falls", 90, 30),
            stop(d, "d2s4", "13:15", "Lunch at a dhaba near Vibhooti Falls", 60, 250, cat="meal", place=P("Dhaba near Vibhooti Falls", 14.5990, 74.5500)),
            stop(d, "d2s5", "15:30", "Mirjan Fort", 75, 0),
            stop(d, "d2s6", "17:40", "Sunset at Om Beach", 60, 0, flags={"sun": "sunset", "outdoor": True}),
            stop(d, "d2s7", "19:30", "Dinner at Namaste Cafe", 90, 350),
        ], legs=[
            Leg(mode="cab", planned_minutes=50, cost_pp=600, road_type="ghat", source_ref="Yana Caves — a 50 minute drive by cab"),
            Leg(mode="cab", road_type="ghat"), Leg(mode="walk"), Leg(mode="cab"), Leg(mode="cab"), Leg(mode="walk"),
        ]),
        Day(index=2, date=dt.date(2026, 12, 14), wake_time="07:30", stops=[
            stop(d, "d3s1", "08:30", "Breakfast at the homestay", 40, 150, cat="meal", place=home.model_copy()),
            stop(d, "d3s2", "09:45", "Half Moon Beach", 90, 0, cat="trek"),
            stop(d, "d3s3", "11:30", "Paradise Beach", 120, 0),
            stop(d, "d3s4", "14:00", "Lunch at Namaste Cafe", 60, 300),
            stop(d, "d3s5", "18:30", "Gokarna Bus Stand (7:00 pm bus to Pune)", 30, 900, flags={"optional": False}),
        ], legs=[Leg(mode="walk"), Leg(mode="walk"), Leg(mode="walk"), Leg(mode="cab")]),
    ]
    plan = Plan(id="sample-gokarna", title="Gokarna beach trek weekend", destination="Gokarna", origin="Pune",
                start_date=dt.date(2026, 12, 12), party_size=5, budget_pp=6000, days=days, source_type="sample",
                notes=["Generated by a general AI assistant; coordinates approximate."])
    labels = [
        {"rule_id": "closed_on_arrival", "stop_id": "d1s6", "why": "Temple closes 12:30-17:00"},
        {"rule_id": "impossible_leg", "stop_id": "d2s2", "why": "Gokarna to Yana is a ghat road, about 2 h"},
        {"rule_id": "missed_sun", "stop_id": "d2s6", "why": "Delay from Yana pushes Om Beach past sunset"},
        {"rule_id": "meal_gap", "stop_id": None, "day_index": 1, "why": "The delay pushes lunch past 5 h after breakfast"},
        {"rule_id": "booking_needed", "stop_id": "d1s1", "why": "Friday overnight bus"},
    ]
    return plan, labels


def hampi() -> tuple[Plan, list[dict]]:
    d = curated.destination_by_id("hampi")
    train = stop(d, "h1s1", "06:30", "Hosapete Junction (overnight train from Bengaluru)", 20, 500,
                 flags={"booking_needed": True, "optional": False})
    train.place.facts.append(Evidence(kind="booking", label="Weekend sleeper berths from Bengaluru fill up; check availability on IRCTC", source="TripMate curated layer (verify)"))
    days = [
        Day(index=0, date=dt.date(2026, 12, 19), wake_time="06:00", stay_cost_pp=700, stops=[
            train,
            stop(d, "h1s2", "07:30", "Breakfast at Mango Tree Restaurant", 45, 150),
            stop(d, "h1s3", "08:30", "Hampi Bazaar", 60, 0),
            stop(d, "h1s4", "10:00", "Vittala Temple", 120, None),
            stop(d, "h1s5", "12:30", "Lunch at Mango Tree Restaurant", 60, 250),
            stop(d, "h1s6", "14:00", "Virupaksha Temple", 60, None),
            stop(d, "h1s7", "15:30", "Lotus Mahal", 90, None),
            stop(d, "h1s8", "17:30", "Sunset at Hemakuta Hill", 45, 0, flags={"sun": "sunset", "outdoor": True}),
            stop(d, "h1s9", "19:30", "Dinner at Mango Tree Restaurant", 60, 300),
        ], legs=[Leg(mode="cab", cost_pp=100), Leg(mode="walk"), Leg(mode="cab", cost_pp=60), Leg(mode="cab", cost_pp=60),
                 Leg(mode="walk"), Leg(mode="cab", cost_pp=60), Leg(mode="cab", cost_pp=60), Leg(mode="walk")]),
        Day(index=1, date=dt.date(2026, 12, 20), wake_time="05:45", stops=[
            stop(d, "h2s1", "06:15", "Sunrise at Matanga Hill", 75, 0, flags={"sun": "sunrise", "outdoor": True}),
            stop(d, "h2s2", "08:30", "Breakfast at Mango Tree Restaurant", 45, 150),
            stop(d, "h2s3", "11:00", "Hosapete Junction (train to Bengaluru)", 30, 500, flags={"optional": False}),
        ], legs=[Leg(mode="walk"), Leg(mode="cab", cost_pp=100)]),
    ]
    plan = Plan(id="sample-hampi", title="Hampi ruins weekend", destination="Hampi", origin="Bengaluru",
                start_date=dt.date(2026, 12, 19), party_size=4, budget_pp=4000, days=days, source_type="sample")
    labels = [
        {"rule_id": "closed_on_arrival", "stop_id": "h1s6", "why": "Virupaksha closes 13:00-17:00"},
        {"rule_id": "meal_gap", "stop_id": None, "day_index": 0, "why": "Lunch ends 13:30, dinner 19:30"},
        {"rule_id": "booking_needed", "stop_id": "h1s1", "why": "Overnight train"},
    ]
    return plan, labels


def rishikesh() -> tuple[Plan, list[dict]]:
    d = curated.destination_by_id("rishikesh")
    cafe = P("Cafe near Laxman Jhula", 30.1240, 78.3290)
    days = [
        Day(index=0, date=dt.date(2026, 12, 26), wake_time="05:30", stay_cost_pp=600, stops=[
            stop(d, "r1s1", "06:00", "Rishikesh ISBT (overnight Volvo from Delhi)", 20, 700, flags={"optional": False}),
            stop(d, "r1s2", "07:00", "Breakfast near Laxman Jhula", 45, 150, cat="meal", place=cafe.model_copy()),
            stop(d, "r1s3", "08:30", "River rafting at Shivpuri", 180, 600),
            stop(d, "r1s4", "12:30", "Lunch near Laxman Jhula", 60, 250, cat="meal", place=cafe.model_copy()),
            stop(d, "r1s5", "14:00", "Neer Garh Waterfall", 90, None),
            stop(d, "r1s6", "16:30", "Beatles Ashram", 60, None),
            stop(d, "r1s7", "18:00", "Ganga Aarti at Triveni Ghat", 60, 0, cat="event"),
            stop(d, "r1s8", "20:00", "Dinner near Laxman Jhula", 60, 300, cat="meal", place=cafe.model_copy()),
        ], legs=[Leg(mode="cab", cost_pp=100), Leg(mode="cab", cost_pp=150), Leg(mode="cab", cost_pp=150), Leg(mode="cab", cost_pp=80),
                 Leg(mode="cab", cost_pp=80), Leg(mode="cab", cost_pp=80), Leg(mode="cab", cost_pp=80)]),
        Day(index=1, date=dt.date(2026, 12, 27), wake_time="07:30", stops=[
            stop(d, "r2s1", "08:00", "Breakfast near Laxman Jhula", 45, 150, cat="meal", place=cafe.model_copy()),
            stop(d, "r2s2", "09:30", "Laxman Jhula", 120, 0),
            stop(d, "r2s3", "12:00", "Lunch near Laxman Jhula", 60, 250, cat="meal", place=cafe.model_copy()),
            stop(d, "r2s4", "13:30", "Beatles Ashram", 90, None),
            stop(d, "r2s5", "16:00", "Triveni Ghat", 120, 0),
            stop(d, "r2s6", "18:15", "Rishikesh ISBT", 10, 0, flags={"optional": False}),
            stop(d, "r2s7", None, "Delhi Kashmere Gate ISBT", 0, 700, cat="transit",
                 place=P("Delhi Kashmere Gate ISBT", 28.6676, 77.2280), flags={"optional": False}),
        ], legs=[Leg(mode="walk"), Leg(mode="walk"), Leg(mode="cab", cost_pp=80), Leg(mode="cab", cost_pp=80), Leg(mode="cab", cost_pp=60),
                 Leg(mode="bus", fixed_departure="18:15", departures=["16:30", "18:15"], service="Volvo to Delhi")]),
    ]
    plan = Plan(id="sample-rishikesh", title="Rishikesh rafting weekend", destination="Rishikesh", origin="Delhi",
                start_date=dt.date(2026, 12, 26), party_size=3, budget_pp=4500, days=days, source_type="sample")
    labels = [
        {"rule_id": "closed_on_arrival", "stop_id": "r1s6", "why": "Beatles Ashram closes 16:00"},
        {"rule_id": "booking_needed", "stop_id": "r1s3", "why": "Rafting slots"},
        {"rule_id": "missed_departure", "stop_id": "r2s6", "why": "Last Volvo 18:15; reach ISBT ~18:35"},
        {"rule_id": "over_budget", "stop_id": None, "day_index": 1, "why": "Cabs and rafting push the total past ₹4,500"},
        {"rule_id": "meal_gap", "stop_id": None, "day_index": 0, "why": "Lunch ends 13:30, dinner 20:00"},
        {"rule_id": "meal_gap", "stop_id": None, "day_index": 1, "why": "No dinner before the bus"},
    ]
    return plan, labels


def pondicherry() -> tuple[Plan, list[dict]]:
    d = curated.destination_by_id("pondicherry")
    cafe = P("Cafe in White Town", 11.9340, 79.8340)
    stand = P("Puducherry bus stand", 11.9337, 79.8183)
    days = [
        Day(index=0, date=dt.date(2026, 12, 26), wake_time="05:30", stay_cost_pp=1000, stops=[
            stop(d, "p1s1", "09:00", "Puducherry bus stand (bus from Chennai)", 20, 300, cat="transit", place=stand.model_copy(), flags={"optional": False}),
            stop(d, "p1s2", "10:00", "Sri Aurobindo Ashram", 60, None),
            stop(d, "p1s3", "11:30", "Promenade Beach", 60, 0),
            stop(d, "p1s4", "13:00", "Lunch in White Town", 60, 400, cat="meal", place=cafe.model_copy()),
            stop(d, "p1s5", "14:10", "Auroville Visitors Centre", 60, None),
            stop(d, "p1s6", "15:30", "Matrimandir viewing", 60, None),
            stop(d, "p1s7", "19:30", "Dinner in White Town", 75, 500, cat="meal", place=cafe.model_copy()),
        ], legs=[Leg(mode="cab", cost_pp=80), Leg(mode="walk"), Leg(mode="walk"),
                 Leg(mode="cab", planned_minutes=10, cost_pp=200, source_ref="a 10 minute drive to Auroville"), Leg(mode="walk"), Leg(mode="cab", cost_pp=200)]),
        Day(index=1, date=dt.date(2026, 12, 27), wake_time="07:30", stops=[
            stop(d, "p2s1", "08:00", "Breakfast in White Town", 45, 200, cat="meal", place=cafe.model_copy()),
            stop(d, "p2s2", "09:30", "Paradise Beach via Chunnambar Boat House", 180, None),
            stop(d, "p2s3", "13:30", "Lunch in White Town", 60, 400, cat="meal", place=cafe.model_copy()),
            stop(d, "p2s4", "15:00", "Puducherry bus stand (bus to Chennai)", 20, 300, cat="transit", place=stand.model_copy(), flags={"optional": False}),
        ], legs=[Leg(mode="cab", cost_pp=150), Leg(mode="cab", cost_pp=150), Leg(mode="cab", cost_pp=80)]),
    ]
    plan = Plan(id="sample-pondicherry", title="Pondicherry and Auroville", destination="Pondicherry", origin="Chennai",
                start_date=dt.date(2026, 12, 26), party_size=2, budget_pp=5000, days=days, source_type="sample")
    labels = [
        {"rule_id": "impossible_leg", "stop_id": "p1s5", "why": "White Town to Auroville is ~30 min, not 10"},
        {"rule_id": "closing_soon", "stop_id": "p1s6", "why": "Matrimandir viewing closes 16:00"},
        {"rule_id": "booking_needed", "stop_id": "p1s6", "why": "Matrimandir pass"},
        {"rule_id": "meal_gap", "stop_id": None, "day_index": 0, "why": "Up at 5:30 with no breakfast until 13:00"},
        {"rule_id": "meal_gap", "stop_id": None, "day_index": 0, "why": "Lunch ends 14:00, dinner 19:30"},
    ]
    return plan, labels


def lonavala() -> tuple[Plan, list[dict]]:
    d = curated.destination_by_id("lonavala")
    rest = P("Restaurant near Lonavala station", 18.7520, 73.4090)
    days = [
        Day(index=0, date=dt.date(2026, 12, 20), wake_time="06:15", stops=[
            stop(d, "l1s1", "06:40", "Pune Junction", 15, 0, flags={"optional": False}),
            stop(d, "l1s2", "08:30", "Lonavala Station", 15, 0, flags={"optional": False}),
            stop(d, "l1s3", "09:00", "Karla Caves", 120, None),
            stop(d, "l1s4", "11:30", "Lunch near Lonavala station", 60, 300, cat="meal", place=rest.model_copy()),
            stop(d, "l1s5", "13:30", "Bhushi Dam", 60, 0),
            stop(d, "l1s6", "15:00", "Vada pav and chai at Bhushi Dam", 20, 60, cat="meal", place=P("Stalls at Bhushi Dam", 18.7368, 73.3992)),
            stop(d, "l1s7", "16:30", "Sunset at Tiger's Point", 120, 0, flags={"sun": "sunset", "outdoor": True}),
            stop(d, "l1s8", "18:50", "Dinner near Lonavala station", 40, 200, cat="meal", place=rest.model_copy()),
            stop(d, "l1s9", None, "Pune Junction", 0, 0, flags={"optional": False}),
        ], legs=[
            Leg(mode="train", fixed_departure="07:00", departures=["07:00", "08:05"], cost_pp=30, service="Pune–Lonavala local"),
            Leg(mode="cab", cost_pp=120, road_type="highway"), Leg(mode="cab", cost_pp=120), Leg(mode="cab", cost_pp=80),
            Leg(mode="walk"), Leg(mode="cab", cost_pp=120), Leg(mode="cab", cost_pp=120),
            Leg(mode="train", fixed_departure="19:40", departures=["19:40", "20:55"], cost_pp=30, service="Lonavala–Pune local"),
        ]),
    ]
    plan = Plan(id="sample-lonavala", title="Lonavala day trip by local train", destination="Lonavala", origin="Pune",
                start_date=dt.date(2026, 12, 20), party_size=4, budget_pp=1500, days=days, source_type="sample",
                notes=["A well-made plan: it should pass with a high score."])
    return plan, []


BUILDERS = {"gokarna": gokarna, "hampi": hampi, "rishikesh": rishikesh, "pondicherry": pondicherry, "lonavala": lonavala}


def snapshot(plan: Plan, old: World | None) -> World:
    """Fetch OSRM routes for every road leg and Open-Meteo weather per day centre."""
    from services.tools.osrm import route as osrm_route
    from services.tools.weather import hourly_forecast

    world = World(snapshot_at=dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat())
    for day in plan.days:
        for i, leg in enumerate(day.legs):
            a, b = day.stops[i].place, day.stops[i + 1].place
            if leg.mode not in ("cab", "car", "bike", "bus"):
                continue
            key = route_key(a, b, leg.mode)
            if old and key in old.routes:
                world.routes[key] = old.routes[key]
                continue
            try:
                world.routes[key] = osrm_route((a.lat, a.lon), (b.lat, b.lon))
                time.sleep(1.0)  # be gentle with the public demo server
            except Exception as e:  # noqa: BLE001
                print(f"  route {a.name} -> {b.name} failed: {e}")
        pts = [(s.place.lat, s.place.lon) for s in day.stops if s.place.lat is not None]
        if pts:
            lat = sum(p[0] for p in pts) / len(pts)
            lon = sum(p[1] for p in pts) / len(pts)
            try:
                world.weather.append(hourly_forecast(lat, lon, day.date, day.date))
            except Exception as e:  # noqa: BLE001
                print(f"  weather failed: {e}")
    return world


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="refresh OSRM and weather snapshots")
    ap.add_argument("only", nargs="*")
    args = ap.parse_args()
    SAMPLES.mkdir(parents=True, exist_ok=True)
    for name, build in BUILDERS.items():
        if args.only and name not in args.only:
            continue
        plan, labels = build()
        path = SAMPLES / f"{name}.json"
        old = None
        if path.exists():
            old = World.model_validate(json.loads(path.read_text()).get("world", {}))
        world = snapshot(plan, None if args.fetch else old) if (args.fetch or old is None) else old
        doc = {"plan": plan.model_dump(mode="json"), "world": world.model_dump(mode="json"), "labels": labels}
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
        print(f"wrote {path.relative_to(SAMPLES.parents[1])}: {len(world.routes)} routes, {len(world.weather)} weather series")


if __name__ == "__main__":
    main()
