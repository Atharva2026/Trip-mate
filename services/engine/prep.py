""""Before you go": a checklist built from what the rehearsal found.

Every item comes from the plan or the rehearsal (a booking tip, a rain or
heat forecast, a beach, a dark walk back), so the list is short and specific.
No money amounts: the list is meant to be shared with the group.
"""

from __future__ import annotations

import datetime as dt
import re

from .hours import fmt_clock
from .models import Plan, RehearsalResult, World

TICKET_MODES = ("train", "bus", "flight", "ferry")


def _names(stops) -> str:
    names = list(dict.fromkeys(s.name for s in stops))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def checklist(plan: Plan, res: RehearsalResult, world: World | None = None, today: dt.date | None = None) -> list[dict]:
    today = today or dt.date.today()
    items: list[dict] = []

    def add(group: str, key: str, text: str, detail: str | None = None, day_index: int | None = None):
        items.append({"id": f"{group}:{_slug(key)}", "group": group, "text": text, "detail": detail, "day_index": day_index})

    stops = [(d, s) for d in plan.days for s in d.stops]
    sights = [(d, s) for d, s in stops if s.category not in ("meal", "transit", "stay") and not s.flags.meal]
    timing = {t.stop_id: t for t in res.stops}
    bps = res.breakpoints

    # Book: what the rehearsal says sells out, then tickets for timed transport.
    booked: set[str] = set()
    for b in bps:
        if b.rule_id == "booking_needed" and b.stop_id:
            booked.add(b.stop_id)
            detail = b.message.split(": ", 1)[-1]
            ride = re.search(r"\(([^)]*\b(?:train|bus|flight|ferry|volvo)\b[^)]*)\)", b.stop_name or "", re.I)
            text = f"Book the {ride.group(1)}" if ride else f"Book {b.stop_name}"
            add("book", b.stop_id, text, f"Day {b.day_index + 1}. {detail}", b.day_index)
    for d in plan.days:
        for i, leg in enumerate(d.legs):
            if leg.mode not in TICKET_MODES or not (leg.service or leg.fixed_departure):
                continue
            if d.stops[i].id in booked or d.stops[i + 1].id in booked:
                continue
            what = leg.service or f"{leg.mode}"
            when = f", {fmt_clock(dt.datetime.combine(d.date, dt.time.fromisoformat(leg.fixed_departure)))}" if leg.fixed_departure else ""
            add("book", f"{d.index}-{i}-{what}", f"Tickets for the {what}",
                f"Day {d.index + 1}{when}. Keep them on your phone, saved for offline.", d.index)

    # Pack: driven by the forecast and the kinds of places.
    rain = [b for b in bps if b.rule_id == "rain_risk"]
    if rain:
        add("pack", "rain", "Rain jacket or umbrella, and a dry bag for your phone",
            " ".join(f"Day {b.day_index + 1}: {b.message}" for b in rain[:2]))
    heat = [b for b in bps if b.rule_id == "heat_risk"]
    if heat:
        add("pack", "heat", "Water bottle, cap and sunscreen", f"Day {heat[0].day_index + 1}: {heat[0].message}")
    beaches = [s for _, s in sights if s.category == "beach" or re.search(r"\bbeach\b", s.name, re.I)]
    if beaches:
        add("pack", "beach", "Swimwear, a towel and a change of clothes", f"For {_names(beaches)}.")
    rough = [s for _, s in sights if s.category in ("trek", "hike", "falls", "cave", "fort", "viewpoint")
             or re.search(r"\b(hill|trek|trail|falls|cave|peak)\b", s.name, re.I)]
    if rough:
        add("pack", "grip", "Shoes with good grip", f"Rocks and trails at {_names(rough[:4])}.")
    temples = [s for _, s in sights if s.category == "temple" or re.search(r"\b(temple|mandir|ashram|church|mosque|dargah)\b", s.name, re.I)]
    if temples:
        add("pack", "temple", "Clothes that cover shoulders and knees",
            f"Most places of worship expect it, and you leave your shoes at the door: {_names(temples[:4])}.")
    sun = {x.day_index: x for x in res.sun}
    dark = []
    for d, s in stops:
        t, sd = timing.get(s.id), sun.get(d.index)
        if t and sd and sd.sunset and s.flags.outdoor and t.end > sd.sunset + dt.timedelta(minutes=30):
            dark.append((d, s, t))
    if dark:
        d, s, t = dark[0]
        add("pack", "torch", "A torch or headlamp",
            f"Day {d.index + 1}: you're outdoors at {s.name} until {fmt_clock(t.end)}, after dark.")
    awake = max((e.meters.awake_h for e in res.timeline), default=0)
    walked = max((e.meters.walk_km_today for e in res.timeline), default=0)
    if awake >= 13:
        add("pack", "power", "Power bank and charging cable", f"Your longest day runs {awake:.0f} hours.")
    if walked >= 6:
        add("pack", "walk", "Comfortable walking shoes", f"You walk about {walked:.0f} km on your busiest day.")
    paid = [s for _, s in sights if s.cost_pp or s.place.entry_fee]
    if paid:
        add("pack", "cash", "Some cash in small notes",
            f"{len(paid)} {'places charge' if len(paid) != 1 else 'place charges'} entry, and autos and small stalls often want cash.")

    # On the day.
    for d in plan.days:
        first = next((t for t in res.stops if t.day_index == d.index), None)
        opener = d.stops[0] if d.stops else None
        if opener and opener.category == "transit" and d.index == 0:
            continue  # arriving overnight: you're on the bus or train, not in bed
        if first and first.start.time() <= dt.time(6, 30):
            alarm = first.start - dt.timedelta(minutes=45)
            add("day", f"alarm-{d.index}", f"Alarm for {fmt_clock(alarm)} on Day {d.index + 1}",
                f"{first.name} starts at {fmt_clock(first.start)}.", d.index)
    far = [d for d in plan.days if d.date > today + dt.timedelta(days=15)]
    if far:
        add("day", "forecast", "Check the forecast again closer to the trip",
            f"Forecasts only reach about 15 days ahead, so Day {far[0].index + 1} has none yet. Rehearse again then.")
    if any(s.flags.outdoor for _, s in stops):
        add("day", "offline", f"Download an offline map of {plan.destination or 'the area'}",
            "Signal is patchy at beaches, hills and ruins.")
    return items
