"""Photos for a plan's stops, and the best-known places near it.

Sources, in order of trust:

1. Wikidata items near each stop whose name matches it: a curated photo, a
   one-line description and the Wikipedia article.
2. Geotagged Wikimedia Commons photos near the stop, used only when the file's
   name carries the stop's own distinctive words ("Kudle", "Mirjan"), never just
   the town's name, and never a different kind of place ("temple" for a beach).
3. For places worth adding: notable Wikidata items and named OpenStreetMap
   sights around each day, ranked by how well known they are, minus what the
   plan already has.

Meals, stays and transit get no photo: a picture of the town is not a picture
of your breakfast. Nothing here affects the rehearsal or the score.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Callable

from services.engine.models import Plan, now_iso
from services.engine.travel import haversine_km
from services.tools import wikimedia

STAY_WORDS = re.compile(r"\b(homestay|home stay|hotel|hostel|guest ?house|resort|villa|airbnb|camp|stay|room)\b", re.I)
SKIP_CATEGORIES = {"meal", "cafe", "restaurant", "transit", "stay"}

# Words that say what kind of place something is. A photo whose name has a
# different kind of place than the stop is a photo of something else.
KINDS = {"beach", "temple", "fort", "fall", "waterfall", "cave", "museum", "church", "mosque", "lake", "island", "hill",
         "river", "market", "palace", "station", "school", "road", "street", "town", "city", "village", "house", "farm",
         "hotel", "restaurant", "cafe", "bridge", "dam", "garden", "park", "peak", "port"}
GENERIC = KINDS | {
    "at", "of", "to", "in", "on", "by", "an", "or", "is", "as", "be", "we", "my", "go", "up", "mp", "pxl", "dc",
    "the", "and", "near", "for", "with", "from", "via", "visit", "explore", "day",
    "point", "view", "viewpoint", "sunset", "sunrise", "trek", "hike", "trail", "breakfast", "lunch", "dinner",
    "brunch", "shack", "dhaba", "homestay", "stay", "bus", "stand", "railway", "overnight", "morning", "evening",
    "afternoon", "night", "jpg", "jpeg", "png", "img", "dsc", "photo", "panoramio", "shri", "sri", "lord", "india",
    "indian", "karnataka", "kerala", "goa", "maharashtra", "rajasthan", "state", "district", "half", "full", "old",
    "new", "small", "big", "great", "little", "february", "january", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december", "side", "front", "rear", "entry", "main", "top",
}
SETTLEMENT = re.compile(
    r"\b(village|town|city|human settlement|census|district|taluk|tehsil|state of|country|railway station|"
    r"bus station|station|school|college|university|hospital|road|highway|bridge|company|organi[sz]ation|"
    r"constituency|panchayat|river|stream|watercourse|bay|sea|airport|neighbou?rhood|suburb|locality|hamlet|"
    r"administrative|municipality|ward|business|hotel|hostel|resort|restaurant|shop|bank|post office|port|harbou?r|"
    r"creek|estuary|dock|jetty|office|factory|plant)\b", re.I)
TOURIST = re.compile(r"\b(tourist attraction|island|lake|sanctuary|national park|heritage|garden|scenic|attraction)\b", re.I)
WD_KIND = [
    ("beach", r"beach"), ("falls", r"waterfall"), ("cave", r"cave"), ("fort", r"fort|castle|palace"),
    ("temple", r"temple|church|mosque|shrine|matha|basilica|cathedral|gurdwara|monastery"),
    ("museum", r"museum|gallery"), ("viewpoint", r"viewpoint|mountain pass|lighthouse"),
    ("trek", r"mountain|hill|peak"), ("monument", r"monument|memorial|ruins|archaeological"),
]
LABEL = {"beach": "Beach", "falls": "Waterfall", "cave": "Cave", "viewpoint": "Viewpoint", "fort": "Fort",
         "monument": "Monument", "museum": "Museum", "temple": "Temple", "sight": "Sight", "trek": "Hill or peak"}
DURATION = {"beach": 90, "falls": 60, "cave": 60, "viewpoint": 45, "fort": 90, "monument": 45, "museum": 90,
            "temple": 60, "sight": 75, "trek": 120}
BASE_FAME = {"beach": 3, "falls": 3, "fort": 3, "cave": 3, "viewpoint": 2, "museum": 2, "monument": 1, "temple": 1,
             "sight": 2, "trek": 0}


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return haversine_km(a[0], a[1], b[0], b[1])


def _norm(w: str) -> str:
    w = w.lower()
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def tokens(text: str) -> set[str]:
    return {_norm(w) for w in re.findall(r"[A-Za-z]{2,}", text or "")}


def overlap(a: set[str], b: set[str]) -> bool:
    """Shared words, allowing spelling variants that share a stem ("Mirjan", "Mirjana")."""
    return any(x == y or (min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x))) for x in a for y in b)


def distinctive(text: str, dest: set[str]) -> set[str]:
    return tokens(text) - GENERIC - dest


@dataclass
class Fetch:
    notable_near: Callable[..., list[dict] | None] = wikimedia.notable_near
    commons_near: Callable[..., list[dict] | None] = wikimedia.commons_near
    sights_near: Callable[..., list[dict]] = None  # type: ignore[assignment]
    voyage_listings: Callable[[str], list[dict] | None] = wikimedia.voyage_listings

    def __post_init__(self):
        if self.sights_near is None:
            from services.tools.overpass import sights_near

            self.sights_near = sights_near


def plan_key(plan: Plan) -> str:
    parts = [plan.destination or ""] + [f"{s.id}:{s.name}:{s.place.lat}:{s.place.lon}" for _, s in plan.all_stops()]
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def wants_photo(stop) -> bool:
    return (stop.place.lat is not None and stop.category not in SKIP_CATEGORIES and not STAY_WORDS.search(stop.name))


def centers(plan: Plan) -> list[tuple[float, float]]:
    """One point per day (the mean of its sights), merged when days are close together."""
    out: list[tuple[float, float]] = []
    for d in plan.days:
        pts = [(s.place.lat, s.place.lon) for s in d.stops if s.place.lat is not None and s.category != "transit"]
        if not pts:
            continue
        c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        if all(_km(c, o) > 8 for o in out):
            out.append(c)
    return out


def _conflicts(file_tokens: set[str], stop_tokens: set[str]) -> bool:
    """The file names a different kind of place than the stop does."""
    return bool((file_tokens & KINDS) - stop_tokens)


def _media(file: str, source: str, **extra) -> dict:
    return {"image": wikimedia.thumb_url(file, 800), "thumb": wikimedia.thumb_url(file, 240), "file": file,
            "image_page": wikimedia.file_page(file), "source": source, **extra}


NAME_KIND = [("beach", r"beach"), ("falls", r"falls|waterfall"), ("cave", r"cave"), ("fort", r"fort|palace|castle"),
             ("temple", r"temple|mandir|ashram|church|mosque|basilica|matha?"), ("museum", r"museum|gallery"),
             ("viewpoint", r"viewpoint|point|hill|peak|lookout"), ("sight", r"lake|island|bridge|ghat|garden")]


def _first_sentence(text: str, limit: int = 170) -> str | None:
    text = re.sub(r"^#\d+\.?\s*", "", text or "").strip()
    if not text:
        return None
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    out = m.group(1) if m else text
    return out if len(out) <= limit else out[: limit - 1].rsplit(" ", 1)[0] + "…"


def _kind_from_name(name: str) -> str | None:
    return next((k for k, pat in NAME_KIND if re.search(rf"\b({pat})", name, re.I)), None)


def _kind(item: dict) -> str:
    text = " ".join(item.get("types") or []) + " " + (item.get("description") or "")
    return next((k for k, pat in WD_KIND if re.search(pat, text, re.I)), "sight")


def _is_settlement(item: dict) -> bool:
    return bool(SETTLEMENT.search(" ".join(item.get("types") or []) + " " + (item.get("description") or "")))


def match_wikidata(stop, items: list[dict], dest: set[str]) -> dict | None:
    st = tokens(stop.name)
    want = distinctive(stop.name, dest)
    best = None
    for it in items:
        if not it.get("file"):
            continue
        km = _km((stop.place.lat, stop.place.lon), (it["lat"], it["lon"]))
        label = distinctive(it["name"], dest)
        if km > 3 or not label or not label <= st:
            continue
        ftoks = tokens(it["file"])
        if _is_settlement(it) and (label != want or _conflicts(ftoks, st)):
            continue  # "Kumta" the town is not "Kumta Beach"
        if _conflicts(tokens(it["name"]), st):
            continue
        rank = (len(label), it.get("links", 0), -km)
        if best is None or rank > best[0]:
            best = (rank, it)
    return best[1] if best else None


def _named(name: str) -> set[str]:
    return tokens(name) - (GENERIC - KINDS)  # "Gokarna Main Beach" -> {gokarna, beach}


def can_match_commons(name: str, dest: set[str]) -> bool:
    return bool(distinctive(name, dest)) or len(_named(name)) >= 2


def match_commons(stop, files: list[dict], dest: set[str]) -> dict | None:
    st = tokens(stop.name)
    want = distinctive(stop.name, dest)
    named = _named(stop.name)
    if not can_match_commons(stop.name, dest):
        return None
    best = None
    for f in files:
        ft = tokens(re.sub(r"\.\w+$", "", f["file"]))
        if (want and not want <= ft) or (not want and not named <= ft) or _conflicts(ft, st):
            continue
        rank = (len(ft & st), -len(ft - st), -f.get("dist", 0))
        if best is None or rank > best[0]:
            best = (rank, f)
    return best[1] if best else None


def _near(plan: Plan, lat: float, lon: float) -> dict | None:
    best = None
    for d in plan.days:
        for s in d.stops:
            if s.place.lat is None or s.category in ("transit", "stay"):
                continue
            km = _km((lat, lon), (s.place.lat, s.place.lon))
            if s.category == "meal" or s.flags.meal:
                km += 0.5  # name a sight as the landmark when one is about as close
            if best is None or km < best["km"]:
                best = {"day_index": d.index, "stop_id": s.id, "stop_name": s.name, "km": km,
                        "real": round(_km((lat, lon), (s.place.lat, s.place.lon)), 1)}
    if best:
        best["km"] = best.pop("real")
    return best


def build(plan: Plan, fetch: Fetch | None = None, max_places: int = 10) -> dict:
    fetch = fetch or Fetch()
    dest = tokens(plan.destination)
    failures = 0
    calls = 0

    items: dict[str, dict] = {}
    sights: list[dict] = []
    osm_down = False
    for lat, lon in centers(plan):
        calls += 1
        got = fetch.notable_near(lat, lon, km=20)
        if got is None:
            failures += 1
        for it in got or []:
            items.setdefault(it["qid"], it)
        if osm_down:
            continue  # OpenStreetMap already failed this run; don't wait on it again
        calls += 1
        got_sights = fetch.sights_near(lat, lon, radius_m=12000)
        if got_sights is None:
            failures += 1
            osm_down = True
        sights.extend(got_sights or [])
    pool = list(items.values())
    listings: list[dict] = []
    if plan.destination:
        calls += 1
        got_l = fetch.voyage_listings(plan.destination)
        if got_l is None:
            failures += 1
        for li in got_l or []:
            if li["type"] == "go" and not _kind_from_name(li["name"]):
                continue  # stations and bus stands, not sights
            if SETTLEMENT.search(li["name"]) or not any(_km((li["lat"], li["lon"]), c) < 40 for c in centers(plan)):
                continue
            listings.append(li)

    # Photos for the stops
    stops: dict[str, dict] = {}
    used_qids: set[str] = set()
    by_place: dict[tuple, dict | None] = {}
    for _, s in plan.all_stops():
        if not wants_photo(s):
            continue
        key = (s.name.lower(), round(s.place.lat, 3), round(s.place.lon, 3))
        if key in by_place:
            if by_place[key]:
                stops[s.id] = by_place[key]
            continue
        m = None
        it = match_wikidata(s, pool, dest)
        if it:
            used_qids.add(it["qid"])
            m = _media(it["file"], "Wikidata", title=it["name"], description=it.get("description"),
                       wikipedia=it.get("wikipedia"), qid=it["qid"])
        elif can_match_commons(s.name, dest):
            calls += 1
            files = fetch.commons_near(s.place.lat, s.place.lon, radius_m=700)
            if files is None:
                failures += 1
            f = match_commons(s, files or [], dest)
            if f:
                m = _media(f["file"], "Wikimedia Commons", title=s.name, description=None, wikipedia=None)
        li = next((li for li in listings if _km((li["lat"], li["lon"]), (s.place.lat, s.place.lon)) < 1.0
                   and overlap(distinctive(li["name"], dest) or tokens(li["name"]), tokens(s.name))), None)
        if li and m and not m.get("description"):
            m["description"] = _first_sentence(li["content"])
            m["about_url"] = li["url"]
        by_place[key] = m
        if m:
            stops[s.id] = m

    # Places worth adding
    planned = [(s, tokens(s.name)) for _, s in plan.all_stops() if s.place.lat is not None]

    def in_plan(name: str, lat: float, lon: float) -> bool:
        nt = distinctive(name, dest)
        for s, st in planned:
            km = _km((lat, lon), (s.place.lat, s.place.lon))
            if km < 0.3 or (km < 0.8 and (not nt or overlap(nt, st))):
                return True
            if km < 3 and nt and all(overlap({t}, st) for t in nt):
                return True
        return False

    cands: list[dict] = []
    for li in listings:
        if in_plan(li["name"], li["lat"], li["lon"]):
            continue
        kind = _kind_from_name(li["name"]) or "sight"
        twin = next((c for c in cands if _km((c["lat"], c["lon"]), (li["lat"], li["lon"])) < 1.0
                     and overlap(distinctive(c["name"], dest), distinctive(li["name"], dest))), None)
        if twin:
            continue
        cands.append({"id": f"wv:{li['name']}", "name": li["name"], "description": _first_sentence(li["content"]),
                      "category": kind, "lat": li["lat"], "lon": li["lon"], "file": li.get("image"),
                      "wikipedia": None, "about_url": li["url"], "opening_hours": None, "entry_fee": None,
                      "osm_id": None, "qid": li.get("wikidata"), "fame": 20 + (2 if li.get("image") else 0)})
    for it in pool:
        if it["qid"] in used_qids or _is_settlement(it) or not distinctive(it["name"], dest):
            continue
        if _kind(it) == "sight" and not TOURIST.search(" ".join(it.get("types") or []) + " " + (it.get("description") or "")):
            continue  # only places people go to see
        if in_plan(it["name"], it["lat"], it["lon"]):
            continue
        kind = _kind(it)
        twin = next((c for c in cands if c.get("qid") == it["qid"] or (
            _km((c["lat"], c["lon"]), (it["lat"], it["lon"])) < 1.0
            and overlap(distinctive(c["name"], dest), distinctive(it["name"], dest)))), None)
        if twin:
            twin["file"] = twin["file"] or it.get("file")
            twin["wikipedia"] = twin["wikipedia"] or it.get("wikipedia")
            twin["fame"] += it.get("links", 0) * 3
            twin["types"] = it.get("types") or []
            continue
        cands.append({"id": it["qid"], "name": it["name"], "description": it.get("description"), "category": kind,
                      "lat": it["lat"], "lon": it["lon"], "file": it.get("file"), "wikipedia": it.get("wikipedia"),
                      "opening_hours": None, "entry_fee": None, "osm_id": None, "types": it.get("types") or [],
                      "fame": it.get("links", 0) * 3 + (4 if it.get("wikipedia") else 0) + BASE_FAME.get(kind, 1)})
    for sg in sights:
        if SETTLEMENT.search(sg["name"]) or in_plan(sg["name"], sg["lat"], sg["lon"]) or not distinctive(sg["name"], dest):
            continue
        twin = next((c for c in cands if (sg.get("wikidata") and c["id"] == sg["wikidata"]) or (
            _km((c["lat"], c["lon"]), (sg["lat"], sg["lon"])) < 1.5
            and overlap(distinctive(c["name"], dest), distinctive(sg["name"], dest)))), None)
        if twin:
            twin["category"] = twin["category"] if twin["category"] != "sight" else sg["category"]
            twin["opening_hours"] = twin["opening_hours"] or sg.get("opening_hours")
            twin["entry_fee"] = twin["entry_fee"] if twin["entry_fee"] is not None else sg.get("entry_fee")
            twin["osm_id"] = twin["osm_id"] or sg.get("osm_id")
            continue
        commons = sg.get("commons") or ""
        cands.append({"id": sg["osm_id"], "name": sg["name"], "description": LABEL.get(sg["category"], "Sight"),
                      "category": sg["category"], "lat": sg["lat"], "lon": sg["lon"],
                      "file": commons.removeprefix("File:") if commons.startswith("File:") else None,
                      "wikipedia": None, "opening_hours": sg.get("opening_hours"), "entry_fee": sg.get("entry_fee"),
                      "osm_id": sg["osm_id"],
                      "fame": (6 if sg.get("wikidata") else 0) + (2 if sg.get("tourism") == "attraction" else 0)
                      + BASE_FAME.get(sg["category"], 1) + (1 if commons else 0)})
    cands.sort(key=lambda c: -c["fame"])

    places = []
    for c in cands[: max_places * 2]:
        if not c["file"] and len(places) < max_places:
            calls += 1
            files = fetch.commons_near(c["lat"], c["lon"], radius_m=600)
            if files is None:
                failures += 1

            class _S:  # a stop-shaped view of the candidate for the matcher
                name = c["name"]

            f = match_commons(_S, files or [], dest)
            c["file"] = f["file"] if f else None
        near = _near(plan, c["lat"], c["lon"])
        if not near:
            continue
        media = _media(c["file"], "Wikimedia Commons") if c["file"] else {}
        places.append({k: v for k, v in c.items() if k != "file"} | {
            "near": near, "duration_min": DURATION.get(c["category"], 60), "label": LABEL.get(c["category"], "Sight"),
            "about_url": c.get("about_url"),
            "types": c.get("types") or [],
            **{k: media.get(k) for k in ("image", "thumb", "image_page")}})
    places.sort(key=lambda p: (p["image"] is None, -p["fame"]))
    places = places[:max_places]

    return {"key": plan_key(plan), "stops": stops, "places": places, "fetched_at": now_iso(),
            "complete": failures == 0, "failed_all": calls > 0 and failures == calls,
            "credit": "Photos from Wikimedia Commons. Places and descriptions from Wikivoyage, Wikidata and OpenStreetMap."}
