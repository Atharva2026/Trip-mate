"""The repair loop: propose fixes, verify each by re-simulating, rank, apply.

A candidate fix is kept only if the engine confirms that it removes the target
breakpoint and adds no new red one. Candidates may come from the deterministic
generator here or from the LLM repair agent; both go through ``verify``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import math
from dataclasses import dataclass, field

from . import operators as ops
from .hours import fmt_clock, try_parse
from .models import Breakpoint, Plan, RehearsalResult, World
from .rehearse import rehearse
from .rules import SUN_LEAD, is_anchor
from .sun import sun_event
from .travel import fmt_minutes

MAX_ROUNDS = 3
MAX_FIXES_PER_BREAKPOINT = 3


@dataclass
class Candidate:
    operator: str  # shift_time | reorder | swap | change_mode | move_day | drop
    summary: str
    plan: Plan
    target: str  # breakpoint id
    params: dict = field(default_factory=dict)


@dataclass
class VerifiedFix:
    id: str
    operator: str
    summary: str
    target: str
    plan: Plan
    result: RehearsalResult
    score_before: int
    score_after: int
    change_size: int
    diff: list[dict]
    params: dict = field(default_factory=dict)

    @property
    def score_gain(self) -> int:
        return self.score_after - self.score_before

    def public(self) -> dict:
        return {
            "id": self.id,
            "operator": self.operator,
            "summary": self.summary,
            "breakpoint_id": self.target,
            "score_before": self.score_before,
            "score_after": self.score_after,
            "score_gain": self.score_gain,
            "change_size": self.change_size,
            "diff": self.diff,
            "removes": None,
        }


def _round_up(m: float, step: int = 5) -> int:
    return int(math.ceil(m / step) * step)


def _timings(res: RehearsalResult) -> dict[str, dt.datetime]:
    return {s.stop_id: s.start for s in res.stops}


# ----------------------------------------------------------------- generation


def propose(plan: Plan, world: World, result: RehearsalResult, bp: Breakpoint) -> list[Candidate]:
    out: list[Candidate] = []
    if bp.rule_id == "over_budget":
        return _budget_candidates(plan, bp)
    if not bp.stop_id or not plan.find_stop(bp.stop_id):
        return out
    day, i = plan.find_stop(bp.stop_id)
    stop = day.stops[i]
    timing = _timings(result)
    n = len(day.stops)

    def add(op: str, summary: str, fn, **params):
        try:
            out.append(Candidate(op, summary, fn(), bp.id, params))
        except (KeyError, IndexError, ValueError):
            pass

    if bp.rule_id in ("closed_on_arrival", "closing_soon"):
        hours = try_parse(stop.place.opening_hours)
        start = timing.get(stop.id)
        if hours and start:
            for s, e in hours.spans_on(start.date()):
                if e - s >= dt.timedelta(minutes=stop.duration_min):
                    when = s if s > start else None
                    if when:
                        add("shift_time", f"Visit {stop.name} at {fmt_clock(when)}, when it opens.",
                            lambda w=when: ops.shift_time(plan, stop.id, ops.hhmm(w)), to=ops.hhmm(when))
                    latest = e - dt.timedelta(minutes=stop.duration_min)
                    if s <= start <= e and latest > s and latest < start:
                        add("shift_time", f"Reach {stop.name} by {fmt_clock(latest)} so the visit fits before it closes.",
                            lambda l=latest: ops.shift_block(plan, day.index, i, -_round_up((start - l).total_seconds() / 60)))
        for alt in world.alternatives:
            if alt.for_stop == stop.id:
                add("swap", f"Swap {stop.name} for {alt.name}, nearby and open then.", lambda a=alt: ops.swap(plan, stop.id, a))

    if bp.rule_id in ("impossible_leg", "missed_departure", "missed_sun", "closing_soon"):
        # How late are we at this stop compared with when it needed to start?
        start = timing.get(stop.id)
        need = None
        if bp.rule_id == "missed_sun" and stop.place.lat is not None and start:
            s = sun_event(start.date(), stop.place.lat, stop.place.lon, plan.tz_offset_min, stop.flags.sun or "sunset")
            if s:
                need = s - SUN_LEAD - dt.timedelta(minutes=5)
        elif bp.rule_id == "impossible_leg" and stop.planned_start and start:
            need = dt.datetime.combine(start.date(), dt.time.fromisoformat(stop.planned_start))
        elif bp.rule_id == "missed_departure":
            leg = day.leg(i)
            if leg.fixed_departure and start:
                need = dt.datetime.combine(start.date(), dt.time.fromisoformat(leg.fixed_departure)) - dt.timedelta(minutes=stop.duration_min + 5)
        late = (start - need).total_seconds() / 60 if (start and need) else 0
        if late > 0:
            delta = _round_up(late)
            first = day.stops[0]
            new_first = timing.get(first.id)
            if new_first and not first.id.startswith("live-"):  # can't start earlier than "now"
                leave = new_first - dt.timedelta(minutes=delta)
                if leave.hour >= 5:
                    add("shift_time", f"Start Day {day.index + 1} {fmt_minutes(delta)} earlier ({first.name} at {fmt_clock(leave)}).",
                        lambda: ops.shift_block(plan, day.index, i if bp.rule_id == "missed_departure" else max(0, i - 1), -delta),
                        delta=-delta)
        if bp.rule_id == "impossible_leg" and start and stop.planned_start:
            planned = dt.datetime.combine(start.date(), dt.time.fromisoformat(stop.planned_start))
            delta = _round_up((start - planned).total_seconds() / 60)
            if delta > 0:
                add("shift_time", f"Plan {stop.name} for {fmt_clock(planned + dt.timedelta(minutes=delta))} and push the rest of Day {day.index + 1} back {fmt_minutes(delta)}.",
                    lambda: ops.shift_rest(plan, day.index, i, delta), delta=delta)
        # Free up time before this stop: drop or move an earlier optional stop.
        for j in range(i - 1, 0, -1):
            prev = day.stops[j]
            if is_anchor(prev, j, n):
                continue
            add("drop", f"Drop {prev.name} from Day {day.index + 1}.", lambda p=prev: ops.drop(plan, p.id))
            for other in plan.days:
                if other.index != day.index and other.stops:
                    add("move_day", f"Move {prev.name} to Day {other.index + 1}.",
                        lambda p=prev, o=other: ops.move_to_day(plan, p.id, o.index, len(o.stops) - 1))
        # Take a faster mode into this stop.
        if i > 0:
            leg = day.leg(i - 1)
            if leg.mode in ("bus", "walk"):
                add("change_mode", f"Take a cab to {stop.name} instead of the {leg.mode}.",
                    lambda: ops.change_mode(plan, day.index, i - 1, "cab", extra_cost_pp=150))

    # Reorder within the day: try every non-anchor position.
    if not is_anchor(stop, i, n) or stop.flags.sun:
        for k in range(1, n - 1):
            if k != i and not is_anchor(day.stops[k], k, n):
                other = day.stops[k]
                where = "before" if k < i else "after"
                add("reorder", f"See {stop.name} {where} {other.name} on Day {day.index + 1}.", lambda k=k: ops.reorder(plan, stop.id, k), to=k)
    if bp.rule_id in ("closed_on_arrival", "missed_sun") and stop.flags.optional:
        for other in plan.days:
            if other.index != day.index and other.stops:
                add("move_day", f"Move {stop.name} to Day {other.index + 1}.",
                    lambda o=other: ops.move_to_day(plan, stop.id, o.index, len(o.stops) - 1))
        add("drop", f"Drop {stop.name}.", lambda: ops.drop(plan, stop.id))
    return out


def _budget_candidates(plan: Plan, bp: Breakpoint) -> list[Candidate]:
    out = []
    priced = sorted(
        ((s.cost_pp or 0, d, s) for d in plan.days for s in d.stops
         if s.flags.optional and (s.cost_pp or 0) > 0 and not (s.flags.meal or s.category in ("meal", "transit"))),
        key=lambda x: -x[0],
    )
    for cost, d, s in priced[:4]:
        out.append(Candidate("drop", f"Drop {s.name} (saves ₹{cost:,.0f} per person).", ops.drop(plan, s.id), bp.id))
    return out


# --------------------------------------------------------------- verification


def _diff(before_plan: Plan, before: RehearsalResult, after_plan: Plan, after: RehearsalResult) -> list[dict]:
    """Before/after per day for the days that changed."""
    b_t = {s.stop_id: s for s in before.stops}
    a_t = {s.stop_id: s for s in after.stops}
    out = []
    for bd in before_plan.days:
        ad = next((d for d in after_plan.days if d.index == bd.index), None)
        b_ids = [s.id for s in bd.stops]
        a_ids = [s.id for s in ad.stops] if ad else []
        changed = b_ids != a_ids or any(
            (b_t.get(x) and a_t.get(x) and abs((b_t[x].start - a_t[x].start).total_seconds()) >= 60) for x in a_ids
        )
        if not changed:
            continue

        def row(t, status):
            return {"stop_id": t.stop_id, "name": t.name, "start": t.start.isoformat(), "end": t.end.isoformat(), "status": status}

        before_rows = [row(b_t[x], "removed" if x not in a_ids else "same") for x in b_ids if x in b_t]
        after_rows = []
        for pos, x in enumerate(a_ids):
            if x not in a_t:
                continue
            if x not in b_ids:
                st = "added"
            elif b_ids.index(x) != pos and abs(b_ids.index(x) - pos) > (len(b_ids) - len(a_ids)):
                st = "moved"
            elif abs((b_t[x].start - a_t[x].start).total_seconds()) >= 60:
                st = "retimed"
            else:
                st = "same"
            after_rows.append(row(a_t[x], st))
        out.append({"day_index": bd.index, "date": bd.date.isoformat(), "before": before_rows, "after": after_rows})
    return out


def _change_size(before: Plan, after: Plan) -> int:
    b = {s.id: (d.index, i, s.planned_start) for d in before.days for i, s in enumerate(d.stops)}
    a = {s.id: (d.index, i, s.planned_start) for d in after.days for i, s in enumerate(d.stops)}
    size = 3 * len(set(b) ^ set(a))
    for k in set(a) & set(b):
        if a[k][0] != b[k][0]:
            size += 3
        elif a[k] != b[k]:
            size += 1
    return size


def verify(plan: Plan, world: World, base: RehearsalResult, cand: Candidate) -> VerifiedFix | None:
    res = rehearse(cand.plan, world)
    # Write simulated times into stops left without a planned start.
    ops.materialize(cand.plan, _timings(res))
    res = rehearse(cand.plan, world)
    new_ids = {b.id for b in res.breakpoints}
    if cand.target in new_ids:
        return None
    old_reds = {b.id for b in base.reds()}
    if any(b.id not in old_reds for b in res.reds()):
        return None
    fid = "fix_" + hashlib.sha1(f"{base.plan_id}|{base.plan_version}|{cand.target}|{cand.summary}".encode()).hexdigest()[:10]
    return VerifiedFix(
        id=fid,
        operator=cand.operator,
        summary=cand.summary,
        target=cand.target,
        plan=cand.plan,
        result=res,
        score_before=base.score,
        score_after=res.score,
        change_size=_change_size(plan, cand.plan),
        diff=_diff(plan, base, cand.plan, res),
        params=cand.params,
    )


DROP_PENALTY = 12  # losing a stop costs about as much as an amber breakpoint


def utility(f: VerifiedFix) -> float:
    """Score gain, discounted by how much the fix changes the plan."""
    dropped = sum(1 for d in f.diff for r in d["before"] if r["status"] == "removed")
    return f.score_gain - DROP_PENALTY * dropped - 0.5 * f.change_size


def rank(fixes: list[VerifiedFix]) -> list[VerifiedFix]:
    return sorted(fixes, key=lambda f: (-utility(f), f.change_size, f.summary))


def fixes_for(plan: Plan, world: World, base: RehearsalResult, bp: Breakpoint,
              extra: list[Candidate] | None = None, limit: int = MAX_FIXES_PER_BREAKPOINT) -> list[VerifiedFix]:
    seen: set[str] = set()
    verified: list[VerifiedFix] = []
    for cand in [*(extra or []), *propose(plan, world, base, bp)]:
        if cand.summary in seen:
            continue
        seen.add(cand.summary)
        v = verify(plan, world, base, cand)
        if v:
            verified.append(v)
    ranked = rank(verified)
    # Prefer variety: at most one fix per operator in the top results.
    picked, ops_seen = [], set()
    for f in ranked:
        if f.operator not in ops_seen:
            picked.append(f)
            ops_seen.add(f.operator)
        if len(picked) == limit:
            break
    return picked


@dataclass
class Applied:
    fix_id: str
    summary: str
    operator: str
    score_before: int
    score_after: int
    diff: list[dict]


@dataclass
class FixAllOutcome:
    plan: Plan
    result: RehearsalResult
    applied: list[Applied]


def fix_all(plan: Plan, world: World, max_rounds: int = MAX_ROUNDS, _skip: frozenset[str] = frozenset()) -> FixAllOutcome:
    out = _fix_all(plan, world, max_rounds, _skip)
    if _skip:
        return out
    # A stop that ends up dropped makes any earlier step that only moved it pointless.
    # Try again without those steps and keep the shorter run if it scores as well.
    dropped = {r["name"] for a in out.applied if a.operator == "drop"
               for d in a.diff for r in d.get("before", []) if r.get("status") == "removed"}
    wasted = [a for a in out.applied if a.operator != "drop" and any(n in a.summary for n in dropped)]
    if wasted:
        alt = _fix_all(plan, world, max_rounds, frozenset(dropped))
        if alt.result.score >= out.result.score and not alt.result.reds() and len(alt.applied) < len(out.applied):
            return alt
    return out


def _fix_all(plan: Plan, world: World, max_rounds: int, skip: frozenset[str]) -> FixAllOutcome:
    current = plan
    res = rehearse(current, world)
    applied: list[Applied] = []
    for _ in range(max_rounds):
        reds = res.reds()
        if not reds:
            break
        progressed = False
        for bp in reds:
            if bp.id not in {b.id for b in res.reds()}:
                continue  # an earlier fix this round already removed it
            # skip: stop names to drop rather than shuffle (see fix_all).
            best = [f for f in fixes_for(current, world, res, bp, limit=MAX_FIXES_PER_BREAKPOINT if skip else 1)
                    if f.operator == "drop" or not any(n in f.summary for n in skip)]
            if not best:
                continue
            f = best[0]
            applied.append(Applied(f.id, f.summary, f.operator, f.score_before, f.score_after, f.diff))
            current, res = f.plan, f.result
            progressed = True
        if not progressed:
            break
    return FixAllOutcome(plan=current, result=res, applied=applied)
