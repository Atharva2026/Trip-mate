"""Compare two rehearsed plans for the same trip: scores, problems side by side,
day by day effort, which places they share, and a short plain verdict."""

from __future__ import annotations

import re

from .models import Plan, RehearsalResult

SEVERITY_ORDER = {"red": 0, "amber": 1, "tip": 2}


def _norm(name: str) -> str:
    n = re.sub(r"\(.*?\)", "", name.lower())
    n = re.sub(r"^(breakfast|lunch|dinner|sunset|sunrise) (at|near|in) ", "", n)
    return re.sub(r"[^a-z0-9]+", " ", n).strip()


def summary(plan: Plan, res: RehearsalResult) -> dict:
    """What a side of the comparison shows. No money amounts."""
    probs = sorted((b for b in res.breakpoints if b.severity != "tip"), key=lambda b: (SEVERITY_ORDER[b.severity], b.t))
    last: dict[int, dict] = {}
    for e in res.timeline:
        last[e.day_index] = {"awake_h": e.meters.awake_h, "walk_km": e.meters.walk_km_today}
    timing = {s.stop_id: s for s in res.stops}
    days = []
    for d in plan.days:
        ts = [timing[s.id] for s in d.stops if s.id in timing]
        days.append({
            "index": d.index, "date": d.date.isoformat(),
            "stops": [s.name for s in d.stops],
            "starts": ts[0].start.isoformat() if ts else None,
            "ends": ts[-1].end.isoformat() if ts else None,
            "awake_h": last.get(d.index, {}).get("awake_h", 0.0),
            "walk_km": last.get(d.index, {}).get("walk_km", 0.0),
            "red": sum(1 for b in probs if b.day_index == d.index and b.severity == "red"),
            "amber": sum(1 for b in probs if b.day_index == d.index and b.severity == "amber"),
        })
    return {
        "id": plan.id, "title": plan.title, "destination": plan.destination,
        "score": res.score, "confidence": res.confidence,
        "red": sum(1 for b in probs if b.severity == "red"),
        "amber": sum(1 for b in probs if b.severity == "amber"),
        "problems": [{"severity": b.severity, "title": b.title, "message": b.message, "day_index": b.day_index,
                      "stop_name": b.stop_name, "rule_id": b.rule_id} for b in probs if b.rule_id != "over_budget"],
        "days": days,
        "places": [s.name for d in plan.days for s in d.stops if s.category not in ("transit", "stay", "meal") and not s.flags.meal],
    }


def compare(a: Plan, ra: RehearsalResult, b: Plan, rb: RehearsalResult) -> dict:
    sa, sb = summary(a, ra), summary(b, rb)
    na = {_norm(p): p for p in sa["places"]}
    nb = {_norm(p): p for p in sb["places"]}
    shared = [na[k] for k in na if k in nb]
    only_a = [na[k] for k in na if k not in nb]
    only_b = [nb[k] for k in nb if k not in na]
    verdict = []
    if sa["score"] != sb["score"]:
        hi, lo = (sa, sb) if sa["score"] > sb["score"] else (sb, sa)
        side = "A" if hi is sa else "B"
        verdict.append(f"Plan {side} is more likely to work: it scores {hi['score']}, the other {lo['score']}.")
    else:
        verdict.append(f"Both plans score {sa['score']}.")

    def reds(s):
        return {(p["rule_id"], _norm(p["stop_name"] or "")): p for p in s["problems"] if p["severity"] == "red"}

    ra_, rb_ = reds(sa), reds(sb)
    for side, mine, theirs in (("A", ra_, rb_), ("B", rb_, ra_)):
        only = [p for k, p in mine.items() if k not in theirs]
        if only:
            p = only[0]
            more = f" and {len(only) - 1} more" if len(only) > 1 else ""
            verdict.append(f"Only plan {side} breaks here: {p['title'].lower()} at {p['stop_name']}{more}.")
    longest = lambda s: max((d["awake_h"] for d in s["days"]), default=0)  # noqa: E731
    la, lb = longest(sa), longest(sb)
    if abs(la - lb) >= 2:
        side, h = ("A", la) if la > lb else ("B", lb)
        verdict.append(f"Plan {side} has the longer day: {h:g} hours on your feet.")
    day_a = {_norm(n): d["index"] for d in sa["days"] for n in d["stops"]}
    day_b = {_norm(n): d["index"] for d in sb["days"] for n in d["stops"]}
    moved = [f"{na[k]} (Day {day_a[k] + 1} in A, Day {day_b[k] + 1} in B)" for k in na
             if k in nb and k in day_a and k in day_b and day_a[k] != day_b[k]]
    if moved:
        verdict.append(f"{len(moved)} shared place{' is' if len(moved) == 1 else 's are'} on a different day: {', '.join(moved[:3])}.")
    if only_a or only_b:
        verdict.append(f"They share {len(shared)} place{'s' if len(shared) != 1 else ''}; "
                       f"A adds {len(only_a)}, B adds {len(only_b)}.")
    return {"a": sa, "b": sb, "shared": shared, "only_a": only_a, "only_b": only_b, "verdict": verdict}
