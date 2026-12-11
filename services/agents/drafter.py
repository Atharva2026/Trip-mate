"""Drafter agent: a one-line vibe ("3 days in Hampi with 4 friends, ₹4k each")
-> an itinerary written as text, which then goes through the same parser as a
pasted plan. Keeping text as the hand-off means every drafted stop has a
source sentence, just like a pasted one.

With an LLM the draft is written by the model from the curated places; without
one a deterministic planner lays the curated places out greedily, checking
opening hours and the sunset as it goes.
"""

from __future__ import annotations

import datetime as dt
import re

from services.engine.hours import try_parse
from services.engine.sun import sun_event
from services.engine.travel import haversine_km
from services.tools import curated

from . import llm


class DraftError(ValueError):
    pass


def read_vibe(text: str) -> dict:
    low = text.lower()
    days = 2
    m = re.search(r"(\d+)\s*(?:-|\s)?(days?|d\b|nights?|n\b)", low)
    if m:
        days = int(m.group(1)) + (1 if m.group(2).startswith("n") else 0)
    elif re.search(r"\bday ?trip\b|\bone day\b", low):
        days = 1
    elif "weekend" in low:
        days = 2
    days = max(1, min(days, 7))
    party = 1
    m = re.search(r"(\d+)\s*(?:friends|people|of us|adults|pax|travell?ers)", low)
    if m:
        party = int(m.group(1)) + (1 if "friends" in m.group(0) and "with" in low else 0)
    elif re.search(r"couple|partner|wife|husband|girlfriend|boyfriend", low):
        party = 2
    budget = None
    m = re.search(r"(?:₹|\brs\.?|\binr)\s?(\d[\d,]*)\s*(k)?", low) or re.search(r"\b(\d[\d,]*)\s*(k)\b", low)
    if m:
        budget = float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
        if "total" in low and party > 1:
            budget = round(budget / party)
    origin = None
    m = re.search(r"\bfrom\s+([a-z]+(?:\s[a-z]+)?)", low)
    if m:
        origin = m.group(1).title()
    today = dt.date.today()
    start = today + dt.timedelta(days=(5 - today.weekday()) % 7 or 7)  # next Saturday
    from .parser import _date_from

    d = _date_from(text, None)
    if d:
        start = d
    dest = curated.find_destination(text)
    wants = {w for w in ("beach", "temple", "trek", "fort", "sunset", "sunrise", "food", "cafe", "museum", "waterfall", "falls")
             if w in low}
    return {"days": days, "party": party, "budget": budget, "origin": origin, "start": start, "dest": dest, "wants": wants, "text": text}


def _fmt(t: dt.datetime) -> str:
    return t.strftime("%-I:%M %p")


def _travel_min(a: dict, b: dict) -> int:
    km = haversine_km(a["lat"], a["lon"], b["lat"], b["lon"]) * 1.35
    if km < 1.2:
        return int(km / 4.5 * 60) + 5
    factor = {"ghat": 1.6, "hill": 1.8}.get(b.get("road_type") or "", 1.15)
    return int(km / 40 * 60 * factor) + 15


def deterministic_text(v: dict) -> str:
    dest = v["dest"]
    if not dest or not dest.get("places"):
        raise DraftError("I don't have curated places for that destination yet. Paste a plan instead, or set GROQ_API_KEY to let the drafter write one.")
    places = [p for p in dest["places"] if p["category"] not in ("meal", "transit")]
    meals = [p for p in dest["places"] if p["category"] == "meal"]
    typical = dest.get("typical", {})
    meal_cost = int(typical.get("meal", 250))
    stay_cost = int(typical.get("stay_pp", 800))
    # Put what the user asked for first.
    places.sort(key=lambda p: (0 if (p["category"] in v["wants"] or any(w in p["name"].lower() for w in v["wants"])) else 1))
    base = {"lat": dest["center"][0], "lon": dest["center"][1]}
    stay_name = f"a guesthouse in {dest['name']}"
    lines = [f"{v['days']} days in {dest['name']} for {v['party']} " + ("person" if v["party"] == 1 else "people")
             + (f" from {v['origin']}" if v["origin"] else "") + (f" (budget ₹{v['budget']:,.0f} each)" if v["budget"] else ""), ""]
    used: set[str] = set()
    for di in range(v["days"]):
        date = v["start"] + dt.timedelta(days=di)
        at = lambda h, m=0: dt.datetime.combine(date, dt.time(h, m))  # noqa: E731
        lines.append(f"Day {di + 1} ({date:%A %d %b %Y})")
        lines.append(f"- 8:00 AM: Breakfast at the guesthouse (₹{min(meal_cost, 200)}).")
        sunset = sun_event(date, dest["center"][0], dest["center"][1], 330, "sunset")
        spot = next((p for p in places if p["category"] in ("beach", "viewpoint") and p["name"] not in used), None) or \
            next((p for p in places if p["category"] in ("beach", "viewpoint")), None)
        here = base
        # Morning block 8:45 -> 13:15, afternoon block 14:30 -> sunset - 50 min.
        for block_start, block_end in ((at(8, 45), at(13, 15)), (at(14, 30), (sunset - dt.timedelta(minutes=50)) if sunset else at(17, 30))):
            if block_start == at(14, 30):
                m = next((x for x in meals if x["name"] not in used), None)
                lines.append(f"- 1:30 PM: Lunch at {m['name'] if m else 'a local restaurant'} (₹{meal_cost}).")
                if m:
                    used.add(m["name"])
                    here = m
            t = block_start
            while True:
                best = None
                for p in places:
                    if p["name"] in used or (spot and p["name"] == spot["name"]):
                        continue
                    arrive = t + dt.timedelta(minutes=_travel_min(here, p))
                    dur = 120 if p["category"] == "trek" else (90 if p["category"] in ("fort", "museum", "beach") else 60)
                    if arrive + dt.timedelta(minutes=dur) > block_end:
                        continue
                    hours = try_parse(p.get("opening_hours"))
                    if hours and not (hours.is_open(arrive) and hours.is_open(arrive + dt.timedelta(minutes=dur - 1))):
                        continue
                    d = haversine_km(here["lat"], here["lon"], p["lat"], p["lon"])
                    if best is None or d < best[0]:
                        best = (d, p, arrive, dur)
                if not best:
                    break
                d, p, arrive, dur = best
                used.add(p["name"])
                how = "walk" if d < 1.2 else "by cab"
                fee = f" (₹{p['entry_fee']} entry)" if p.get("entry_fee") else ""
                hrs = f"{dur // 60} hour{'s' if dur >= 120 else ''}" + (f" {dur % 60} minutes" if dur % 60 else "")
                lines.append(f"- {p['name']}{fee}, {hrs}, {how}.")
                t, here = arrive + dt.timedelta(minutes=dur), p
        if sunset and spot:
            lines.append(f"- {_fmt(sunset - dt.timedelta(minutes=35))}: Watch the sunset at {spot['name']} (1 hour), by cab.")
            used.add(spot["name"])
        dinner = next((x for x in meals if x["name"] not in used), None)
        lines.append(f"- 7:15 PM: Dinner at {dinner['name'] if dinner else 'a local restaurant'} (₹{meal_cost + 50}).")
        if dinner:
            used.add(dinner["name"])
        if di < v["days"] - 1:
            lines.append(f"Stay: {stay_name} (₹{stay_cost} per person per night).")
        lines.append("")
    return "\n".join(lines)


DRAFT_SYSTEM = """You write a realistic day-by-day travel itinerary in this exact text format:
Title line
Day 1 (Saturday 12 Dec 2026)
- 7:30 AM: Breakfast at ... (₹150).
- 9:00 AM: Place name (₹30 entry), 1.5 hours, by cab.
Stay: ... (₹800 per person per night).
Use ONLY the places listed by the user where possible, respect their opening hours, leave travel time
between stops, include three meals a day and stay within the budget. Prices are rupees per person."""


def draft_text(vibe: str) -> tuple[str, dict]:
    v = read_vibe(vibe)
    if llm.available():
        dest = v["dest"]
        ctx = ""
        if dest:
            ctx = "\n".join(f"- {p['name']} ({p['category']}; hours {p.get('opening_hours') or 'unknown'}; fee {p.get('entry_fee')})"
                            for p in dest.get("places", []))
        user = (f"Request: {vibe}\nStart date: {v['start']:%A %d %B %Y}. Days: {v['days']}. People: {v['party']}."
                + (f" Budget per person: ₹{v['budget']:,.0f}." if v["budget"] else "")
                + (f"\nKnown places in {dest['name']}:\n{ctx}" if dest else ""))
        out = llm.chat(DRAFT_SYSTEM, user, max_tokens=3000)
        if out and re.search(r"(?im)^\s*day\s*1", out):
            return out.strip(), v
    return deterministic_text(v), v
