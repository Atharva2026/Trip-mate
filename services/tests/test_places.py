"""Place photos and nearby places: matching rules, with every network call stubbed."""

from services.agents import places
from services.engine.cli import load
from services.engine.models import Place, Stop
from services.engine.operators import insert_stop
from services.engine.rehearse import rehearse


def _gokarna():
    return load("samples/gokarna.json")


def _fetch(commons_by_stop=None):
    commons_by_stop = commons_by_stop or {}

    def notable_near(lat, lon, km=20):
        return [
            {"qid": "Q1", "name": "Mahabaleshwar Temple", "description": "Hindu temple located in Gokarna", "lat": 14.5433,
             "lon": 74.3175, "file": "Mahabaleshwar entrance.jpg", "links": 9, "wikipedia": "https://en.wikipedia.org/wiki/M",
             "types": ["Hindu temple"]},
            {"qid": "Q2", "name": "Gokarna", "description": "town in Karnataka, India", "lat": 14.55, "lon": 74.32,
             "file": "Gokarna town.jpg", "links": 26, "wikipedia": None, "types": ["village in India"]},
            {"qid": "Q3", "name": "Zostel Gokarna", "description": "hostel in Gokarna", "lat": 14.54, "lon": 74.32,
             "file": None, "links": 2, "wikipedia": None, "types": []},
            {"qid": "Q4", "name": "Shri Hirebeera Temple", "description": "Hindu Temple in Hegde", "lat": 14.47,
             "lon": 74.42, "file": "Hirebeera.jpg", "links": 0, "wikipedia": None, "types": ["Hindu temple"]},
        ]

    def commons_near(lat, lon, radius_m=700):
        for (la, lo), files in commons_by_stop.items():
            if abs(la - lat) < 1e-3 and abs(lo - lon) < 1e-3:
                return [{"file": f, "lat": lat, "lon": lon, "dist": 10 * i} for i, f in enumerate(files)]
        return []

    def sights_near(lat, lon, radius_m=12000):
        return [
            {"name": "Belekan Beach", "lat": 14.51, "lon": 74.345, "category": "beach", "osm_id": "way/1", "wikidata": None,
             "commons": "File:Belekan.jpg", "opening_hours": None, "entry_fee": None, "tourism": None},
            {"name": "Mirjana Fort", "lat": 14.4892, "lon": 74.4176, "category": "fort", "osm_id": "way/2", "wikidata": None,
             "commons": None, "opening_hours": None, "entry_fee": None, "tourism": None},
        ]

    def voyage_listings(title):
        return [
            {"name": "Om Beach", "lat": 14.5191, "lon": 74.3254, "type": "go", "content": "The most famous of the beaches. More.",
             "image": None, "wikidata": None, "url": "https://en.wikivoyage.org/wiki/Gokarna"},
            {"name": "Gokarna Road railway station", "lat": 14.55, "lon": 74.4, "type": "go", "content": "Trains.",
             "image": None, "wikidata": None, "url": "https://en.wikivoyage.org/wiki/Gokarna"},
            {"name": "Nirvana Beach", "lat": 14.47, "lon": 74.36, "type": "see", "content": "#3. A long empty beach. Quiet all day.",
             "image": "Nirvana.jpg", "wikidata": None, "url": "https://en.wikivoyage.org/wiki/Gokarna"},
        ]

    return places.Fetch(notable_near=notable_near, commons_near=commons_near, sights_near=sights_near,
                        voyage_listings=voyage_listings)


def test_stop_photos_follow_the_stop_not_the_town():
    plan, _ = _gokarna()
    stop = {s.name: s for _, s in plan.all_stops()}
    main, kudle = stop["Gokarna Main Beach"], stop["Kudle Beach"]
    out = places.build(plan, _fetch({
        (main.place.lat, main.place.lon): ["Gokarna, February, 2018-5.jpg", "Gokarna Main Beach.jpg"],
        (kudle.place.lat, kudle.place.lon): ["Strawberry Farms, Kudle Beach, Gokarna 01.jpg", "Dry plants in Gokarna.jpg"],
    }))
    temple = stop["Mahabaleshwar Temple"].id
    assert out["stops"][temple]["file"] == "Mahabaleshwar entrance.jpg"
    assert out["stops"][temple]["source"] == "Wikidata"
    assert out["stops"][main.id]["file"] == "Gokarna Main Beach.jpg"
    om = stop["Sunset at Om Beach"]
    assert kudle.id not in out["stops"]  # a farm by the beach is not the beach
    for _, s in plan.all_stops():
        if s.category in ("meal", "transit"):
            assert s.id not in out["stops"]
    assert all("Gokarna town.jpg" != m["file"] for m in out["stops"].values())
    assert out["stops"][temple]["image"].startswith("https://commons.wikimedia.org/wiki/Special:FilePath/")


def test_nearby_places_skip_towns_hostels_and_the_plan():
    plan, _ = _gokarna()
    out = places.build(plan, _fetch())
    names = [p["name"] for p in out["places"]]
    assert "Belekan Beach" in names and "Shri Hirebeera Temple" in names
    assert not {"Gokarna", "Zostel Gokarna", "Mirjana Fort", "Mahabaleshwar Temple"} & set(names)
    beach = next(p for p in out["places"] if p["name"] == "Belekan Beach")
    assert beach["category"] == "beach" and beach["image"] and beach["near"]["km"] < 3
    assert out["complete"] and not out["failed_all"]
    # Traveller-picked listings rank first; transport listings and planned stops are left out.
    assert names[0] == "Nirvana Beach"
    nirvana = out["places"][0]
    assert nirvana["description"] == "A long empty beach." and nirvana["category"] == "beach"
    assert "Gokarna Road railway station" not in names and "Om Beach" not in names


def test_failed_lookups_are_not_cached_as_complete():
    plan, _ = _gokarna()
    f = _fetch()
    f.notable_near = lambda *a, **k: None
    f.voyage_listings = lambda *a, **k: None
    out = places.build(plan, f)
    assert not out["complete"]


def test_insert_stop_goes_where_it_costs_least():
    plan, world = _gokarna()
    day = plan.days[2]
    n = len(day.stops)
    near = day.stops[1]
    s = Stop(id="xnew", name="Tiny shrine", category="temple", duration_min=30,
             place=Place(name="Tiny shrine", lat=near.place.lat + 0.001, lon=near.place.lon, resolved=True))
    p = insert_stop(plan, day.index, s)
    d = next(x for x in p.days if x.index == day.index)
    ids = [x.id for x in d.stops]
    assert len(d.stops) == n + 1 and len(d.legs) == len(d.stops) - 1
    # No other position adds less travel.
    def route_km(stops):
        from services.engine.travel import haversine_km
        return sum(haversine_km(a.place.lat, a.place.lon, b.place.lat, b.place.lon) for a, b in zip(stops, stops[1:]))

    others = [day.stops[:i] + [s] + day.stops[i:] for i in range(1, n)]
    assert route_km(d.stops) <= min(route_km(o) for o in others) + 1e-9
    assert d.stops[-1].category == "transit"  # never after the bus home
    assert plan.days[2].stops[1].id == near.id and len(plan.days[2].stops) == n  # input untouched
    rehearse(p, world)  # still a valid plan


def test_late_for_a_train_written_as_a_stop_is_red():
    plan, world = load("samples/hampi.json")
    day = next(d for d in plan.days if any(s.id == "h2s3" for s in d.stops))
    breakfast = next(s for s in day.stops if s.id == "h2s2")
    assert not any(b.rule_id == "missed_departure" for b in rehearse(plan, world).breakpoints)
    breakfast.duration_min = 200  # linger until the train has gone
    bps = [b for b in rehearse(plan, world).breakpoints if b.rule_id == "missed_departure"]
    assert len(bps) == 1 and bps[0].stop_id == "h2s3" and bps[0].severity == "red"
