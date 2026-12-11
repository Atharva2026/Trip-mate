"""The intake graph: input -> plan -> world -> rehearsal -> summary.

    intake_router -> (drafter ->) parser -> resolver -> transport -> stay -> world -> engine -> narrator

Each node reports progress through ``config["configurable"]["emit"]`` so the
API can stream it over SSE. The engine node is deterministic; LLMs are only
used (optionally) by the drafter, the parser and the narrator.
"""



import datetime as dt
import logging
import re
from pathlib import Path
from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from services.engine import operators as ops
from services.engine.models import Plan, RehearsalResult, World
from services.engine.rehearse import rehearse
from services.engine.travel import fmt_minutes
from services.tools import curated

from . import llm
from .drafter import draft_text
from .parser import draft_to_plan, parse_text
from .resolver import resolve_places, snapshot_world

logger = logging.getLogger("tripmate.graph")
ROOT = Path(__file__).resolve().parents[2]
GTFS_DIR = ROOT / "data" / "gtfs"

STEPS = [
    ("intake", "Reading your input"),
    ("drafter", "Drafting a plan"),
    ("parser", "Turning it into stops"),
    ("resolver", "Finding every place"),
    ("transport", "Checking trains and buses"),
    ("stay", "Checking where you sleep"),
    ("world", "Fetching routes and weather"),
    ("engine", "Rehearsing the trip"),
    ("narrator", "Writing the summary"),
]


class IntakeState(TypedDict, total=False):
    plan_id: str
    input_type: str  # vibe | text | pdf | sample
    text: str
    route: str
    draft: dict
    destination_id: str | None
    plan: dict
    world: dict
    result: dict
    summary: str
    parser: str


def _emit(config: dict | None, step: str, status: str, detail: str | None = None, **extra: Any) -> None:
    fn = ((config or {}).get("configurable") or {}).get("emit")
    if fn:
        label = dict(STEPS).get(step, step)
        fn({"type": "step", "step": step, "label": label, "status": status, "detail": detail, **extra})


def looks_like_vibe(text: str) -> bool:
    t = text.strip()
    has_times = len(re.findall(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|\b\d{1,2}:\d{2}\b", t, re.I)) >= 2
    has_days = bool(re.search(r"(?im)^\s*(?:#+\s*)?\**\s*day\s*\d", t))
    return len(t) < 400 and not has_times and not has_days


def intake(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "intake", "start")
    kind = state.get("input_type") or "text"
    route = "drafter" if kind == "vibe" or (kind == "text" and looks_like_vibe(state.get("text", ""))) else "parser"
    _emit(config, "intake", "done", "A one-line idea: I'll draft a plan first." if route == "drafter" else "A written plan: I'll read it.")
    return {"route": route}


def drafter(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "drafter", "start")
    text, vibe = draft_text(state["text"])
    _emit(config, "drafter", "done", f"{vibe['days']}-day draft for {vibe['dest']['name'] if vibe['dest'] else 'your trip'}")
    return {"text": text, "input_type": "vibe", "destination_id": vibe["dest"]["id"] if vibe["dest"] else None}


def parser(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "parser", "start")
    draft = parse_text(state["text"])
    if not draft["days"]:
        raise ValueError("I couldn't find any days or timed stops in that text. Try a plan with lines like '9:00 AM: Visit the fort'.")
    plan = draft_to_plan(draft, plan_id=state.get("plan_id", "plan"), source_type=state.get("input_type") or "text")
    n = sum(len(d.stops) for d in plan.days)
    _emit(config, "parser", "done", f"{len(plan.days)} days, {n} stops ({draft['parser']} parser)")
    return {"draft": draft, "plan": plan.model_dump(mode="json"), "parser": draft["parser"],
            "destination_id": state.get("destination_id") or draft.get("destination_id")}


def resolver(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "resolver", "start")
    plan = Plan.model_validate(state["plan"])
    dest = curated.destination_by_id(state["destination_id"]) if state.get("destination_id") else curated.find_destination(plan.destination)
    fn = ((config or {}).get("configurable") or {}).get("emit")

    def sub(ev: dict) -> None:
        if fn:
            fn({**ev, "step": "resolver"})

    plan = resolve_places(plan, dest, emit=sub)
    found = sum(1 for s in [s for d in plan.days for s in d.stops] if s.place.lat is not None)
    total = len([s for d in plan.days for s in d.stops])
    _emit(config, "resolver", "done", f"{found} of {total} places located")
    return {"plan": plan.model_dump(mode="json")}


def transport(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "transport", "start")
    plan = Plan.model_validate(state["plan"])
    scheduled = [l for d in plan.days for l in d.legs if l.mode in ("train", "bus", "ferry", "flight")]
    first_last = [s for s in [s for d in plan.days for s in d.stops] if s.category == "transit"]
    if GTFS_DIR.exists() and any(GTFS_DIR.iterdir()):
        detail = "Timetables loaded from data/gtfs"
    else:
        detail = "No timetable feed installed: train and bus times are your plan's; verify on IRCTC or the operator's site"
        if scheduled or first_last:
            note = "Train and bus times come from your plan, not a live timetable. Verify on IRCTC or the operator's site."
            if note not in plan.notes:
                plan.notes.append(note)
    _emit(config, "transport", "done", detail)
    return {"plan": plan.model_dump(mode="json")}


def stay(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "stay", "start")
    plan = Plan.model_validate(state["plan"])
    dest = curated.destination_by_id(state["destination_id"]) if state.get("destination_id") else None
    filled = 0
    for d in plan.days[:-1]:
        if not d.stay_cost_pp and dest and dest.get("typical", {}).get("stay_pp"):
            d.stay_cost_pp = float(dest["typical"]["stay_pp"])
            d.note = d.note or f"Stay in {dest['name']} (typical price, estimate)"
            filled += 1
    if filled:
        plan.notes.append(f"No stay price given for {filled} night(s); used a typical {dest['name']} price.")
    _emit(config, "stay", "done", f"{filled} night(s) priced from typical rates" if filled else "Stays as written")
    return {"plan": plan.model_dump(mode="json")}


def world(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "world", "start")
    plan = Plan.model_validate(state["plan"])
    dest = curated.destination_by_id(state["destination_id"]) if state.get("destination_id") else None
    old = World.model_validate(state["world"]) if state.get("world") else None
    fn = ((config or {}).get("configurable") or {}).get("emit")
    w = snapshot_world(plan, dest, old=old, emit=(lambda ev: fn({**ev, "step": "world"})) if fn else (lambda ev: None))
    _emit(config, "world", "done", f"{len(w.routes)} routes, {len(w.weather)} forecasts")
    return {"world": w.model_dump(mode="json")}


def engine(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "engine", "start")
    plan = Plan.model_validate(state["plan"])
    w = World.model_validate(state["world"])
    res = rehearse(plan, w)
    if any(s.planned_start is None for s in [s for d in plan.days for s in d.stops]):
        # Drafted stops without a clock time get the simulated one, so the plan reads like a schedule.
        ops.materialize(plan, {s.stop_id: s.start for s in res.stops})
        res = rehearse(plan, w)
    _emit(config, "engine", "done", f"Reality Score {res.score}", score=res.score)
    return {"plan": plan.model_dump(mode="json"), "result": res.model_dump(mode="json")}


def summarize(plan: Plan, res: RehearsalResult) -> str:
    reds, ambers = res.counts["red"], res.counts["amber"]
    days = len(plan.days)
    head = f"{plan.title}: Reality Score {res.score} over {days} day{'s' if days != 1 else ''}."
    if not reds and not ambers:
        body = "Nothing breaks in the rehearsal."
    else:
        parts = []
        if reds:
            parts.append(f"{reds} thing{'s' if reds != 1 else ''} will break")
        if ambers:
            noun = "" if reds else f" thing{'s' if ambers != 1 else ''}"
            parts.append(f"{ambers}{noun} will be tight")
        first = res.reds()[0] if reds else next(b for b in res.breakpoints if b.severity == "amber")
        where = f" at {first.stop_name}" if first.stop_name and first.stop_name not in first.message else ""
        msg = first.message.strip()
        msg = (msg[0].lower() + msg[1:]) if msg[:1].isupper() and not msg[1:2].isupper() else msg
        msg = msg if msg.endswith((".", "!", "?")) else msg + "."
        lead = "The first" if len(res.breakpoints) > 1 and (reds + ambers) > 1 else "It"
        body = f"{' and '.join(parts).capitalize()}. {lead} is on Day {first.day_index + 1}{where}: {msg}"
    spend_pp = max(res.spend_pp.values()) if res.spend_pp else 0
    spend = f" Spend comes to ₹{spend_pp:,.0f} per person" + (f" against ₹{plan.budget_pp:,.0f}." if plan.budget_pp else ".")
    conf = "" if res.confidence >= 0.8 else f" Only {res.confidence:.0%} of the facts are verified, so treat the score as a guide."
    return head + " " + body + spend + conf


def narrator(state: IntakeState, config: RunnableConfig | None = None) -> IntakeState:
    _emit(config, "narrator", "start")
    plan = Plan.model_validate(state["plan"])
    res = RehearsalResult.model_validate(state["result"])
    text = summarize(plan, res)
    if llm.available():
        better = llm.chat("Rewrite this trip rehearsal summary in two friendly, plain sentences addressed to the traveller "
                          "as 'you'. The trip has not happened yet: this is a simulation of their plan, so write in the "
                          "present or future tense. Keep every number and place name exactly; add no new facts.",
                          text, max_tokens=300)
        if better and all(str(n) in better for n in re.findall(r"\d+", text)[:3]):
            text = better.strip()
    _emit(config, "narrator", "done", text)
    return {"summary": text}


def _route(state: IntakeState) -> str:
    return state["route"]


def build_intake_graph():
    g = StateGraph(IntakeState)
    for name, fn in (("intake", intake), ("drafter", drafter), ("parser", parser), ("resolver", resolver),
                     ("transport", transport), ("stay", stay), ("world", world), ("engine", engine), ("narrator", narrator)):
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", _route, {"drafter": "drafter", "parser": "parser"})
    g.add_edge("drafter", "parser")
    for a, b in (("parser", "resolver"), ("resolver", "transport"), ("transport", "stay"), ("stay", "world"),
                 ("world", "engine"), ("engine", "narrator"), ("narrator", END)):
        g.add_edge(a, b)
    return g.compile()


_intake = None


def intake_graph():
    global _intake
    if _intake is None:
        _intake = build_intake_graph()
    return _intake


def run_intake(text: str, input_type: str, plan_id: str, emit=None) -> IntakeState:
    return intake_graph().invoke({"text": text, "input_type": input_type, "plan_id": plan_id},
                                 config={"configurable": {"emit": emit}})


def rerun_from_plan(plan: Plan, world_doc: dict | None, emit=None) -> IntakeState:
    """After an edit: refresh the world for changed legs, rehearse and summarise."""
    dest = curated.find_destination(plan.destination)
    state: IntakeState = {"plan": plan.model_dump(mode="json"), "world": world_doc or {},
                          "destination_id": dest["id"] if dest else None}
    cfg = {"configurable": {"emit": emit}}
    state.update(world(state, cfg))
    state.update(engine(state, cfg))
    state.update(narrator(state, cfg))
    return state


__all__ = ["run_intake", "rerun_from_plan", "summarize", "STEPS", "looks_like_vibe", "fmt_minutes", "dt"]
