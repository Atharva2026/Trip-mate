"""Repair agent: extra fix ideas from the LLM, and the repair graph with an
approval interrupt. Ideas from any source are only shown once the engine has
verified them (services.engine.repair.verify)."""

from __future__ import annotations

import logging
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from services.engine import operators as ops
from services.engine.models import Alternative, Breakpoint, Plan, RehearsalResult, World
from services.engine.repair import Candidate, VerifiedFix, fixes_for

from . import llm
from .resolver import overpass_alternatives

logger = logging.getLogger("tripmate.repair_agent")

REPAIR_SYSTEM = """You fix one problem in a day of a trip plan. Propose up to 3 small changes as a JSON array.
Each element is ONE object holding the change and its own "summary" (one short sentence for the traveller).
Allowed changes:
 {"operator": "shift_time", "stop_id": str, "new_start": "HH:MM", "summary": str}
 {"operator": "reorder", "stop_id": str, "new_index": int, "summary": str}
 {"operator": "change_mode", "leg_index": int, "mode": "cab"|"walk"|"bus"|"car"|"bike", "summary": str}
 {"operator": "move_day", "stop_id": str, "day_index": int, "summary": str}
 {"operator": "drop", "stop_id": str, "summary": str}
Example: [{"operator": "shift_time", "stop_id": "d1s3", "new_start": "16:00", "summary": "Visit the fort at 4 pm, after it reopens."}]
Prefer the smallest change."""


def llm_candidates(plan: Plan, bp: Breakpoint) -> list[Candidate]:
    if not llm.available() or not bp.stop_id or not plan.find_stop(bp.stop_id):
        return []
    day, _ = plan.find_stop(bp.stop_id)
    lines = [f"Day {day.index + 1} ({day.date:%a %d %b}), days available: {[d.index for d in plan.days]}"]
    for i, s in enumerate(day.stops):
        lines.append(f"{i}. id={s.id} {s.planned_start or '--:--'} {s.name} ({s.category}, {s.duration_min} min, hours {s.place.opening_hours or 'unknown'})")
        if i < len(day.legs):
            lines.append(f"   leg {i}: {day.legs[i].mode}")
    data = llm.chat_json(REPAIR_SYSTEM, "\n".join(lines) + f"\nProblem: {bp.title}: {bp.message}", max_tokens=800)
    out: list[Candidate] = []
    items = [i for i in data if isinstance(i, dict)] if isinstance(data, list) else []
    # Some models put each summary in its own element after the change; fold it back in.
    for prev, cur in zip(items, items[1:]):
        if prev.get("operator") and not prev.get("summary") and not cur.get("operator") and cur.get("summary"):
            prev["summary"] = cur["summary"]
    for item in items:
        try:
            op = item.get("operator")
            summary = (item.get("summary") or "").strip()[:160]
            if not summary:
                continue
            if op == "shift_time":
                p = ops.shift_time(plan, item["stop_id"], item["new_start"])
            elif op == "reorder":
                p = ops.reorder(plan, item["stop_id"], int(item["new_index"]))
            elif op == "change_mode":
                p = ops.change_mode(plan, day.index, int(item["leg_index"]), item["mode"])
            elif op == "move_day":
                target = next(d for d in plan.days if d.index == int(item["day_index"]))
                p = ops.move_to_day(plan, item["stop_id"], target.index, len(target.stops) - 1)
            elif op == "drop":
                p = ops.drop(plan, item["stop_id"])
            else:
                continue
            out.append(Candidate(op if op != "move_day" else "move_day", summary, p, bp.id, {"by": "llm"}))
        except Exception as e:  # noqa: BLE001
            logger.info("bad LLM fix %s: %s", item, e)
    return out


def propose_fixes(plan: Plan, world: World, result: RehearsalResult, bp: Breakpoint) -> tuple[list[VerifiedFix], World]:
    """Verified fixes for one breakpoint. May enrich the world with OSM alternatives."""
    if bp.rule_id == "closed_on_arrival" and bp.stop_id and not any(a.for_stop == bp.stop_id for a in world.alternatives):
        extra: list[Alternative] = overpass_alternatives(plan, [bp.stop_id])
        if extra:
            world = world.model_copy(update={"alternatives": [*world.alternatives, *extra]})
    fixes = fixes_for(plan, world, result, bp, extra=llm_candidates(plan, bp))
    return fixes, world


# ------------------------------------------------------------ repair graph


class RepairState(TypedDict, total=False):
    plan: dict
    world: dict
    result: dict
    breakpoint_id: str
    fixes: list[dict]
    fix_plans: dict[str, dict]
    chosen: str | None
    applied_plan: dict | None


def _propose(state: RepairState) -> RepairState:
    plan = Plan.model_validate(state["plan"])
    world = World.model_validate(state["world"])
    result = RehearsalResult.model_validate(state["result"])
    bp = next((b for b in result.breakpoints if b.id == state["breakpoint_id"]), None)
    if bp is None:
        return {"fixes": [], "fix_plans": {}}
    fixes, _ = propose_fixes(plan, world, result, bp)
    return {"fixes": [f.public() for f in fixes], "fix_plans": {f.id: f.plan.model_dump(mode="json") for f in fixes}}


def _approval(state: RepairState) -> RepairState:
    if not state.get("fixes"):
        return {"chosen": None}
    # Pause until a person picks a fix (or rejects all with None).
    chosen = interrupt({"fixes": state["fixes"]})
    return {"chosen": chosen}


def _apply(state: RepairState) -> RepairState:
    chosen = state.get("chosen")
    if not chosen or chosen not in (state.get("fix_plans") or {}):
        return {"applied_plan": None}
    return {"applied_plan": state["fix_plans"][chosen]}


def build_repair_graph(checkpointer: Any | None = None):
    g = StateGraph(RepairState)
    g.add_node("propose", _propose)
    g.add_node("approval", _approval)
    g.add_node("apply", _apply)
    g.add_edge(START, "propose")
    g.add_edge("propose", "approval")
    g.add_edge("approval", "apply")
    g.add_edge("apply", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


_repair_graph = None


def repair_graph():
    global _repair_graph
    if _repair_graph is None:
        _repair_graph = build_repair_graph()
    return _repair_graph
