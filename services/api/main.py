"""TripMate Rehearsal API.

    uvicorn services.api.main:app --reload

Anonymous use is allowed: creating a plan returns an ``edit_token`` that the
client sends back as ``X-Edit-Token`` to change it. Signed-in users own their
plans instead. Squad members never see each other's budgets.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

load_dotenv()

from services.agents import graph as agent_graph  # noqa: E402
from services.agents import learning  # noqa: E402
from services.agents.live import replan  # noqa: E402
from services.agents.repair_agent import propose_fixes, repair_graph  # noqa: E402
from services.agents.resolver import add_pair_routes, upgrade_table_routes  # noqa: E402
from services.core.rate_limit import RateLimitExceeded, check_rate_limit  # noqa: E402
from services.engine.cli import load as load_sample  # noqa: E402
from services.engine.models import Plan, RehearsalResult, Traveller, World  # noqa: E402
from services.engine.rehearse import rehearse  # noqa: E402
from services.engine.repair import _diff as repair_diff  # noqa: E402
from services.engine.repair import fix_all  # noqa: E402
from services.tools import curated  # noqa: E402

from .auth import create_access_token, get_current_user_id, hash_password, require_user_id, verify_password  # noqa: E402
from .store import get_store, new_id  # noqa: E402

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("tripmate.api")

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "data" / "samples"
WEB_DIST = ROOT / "apps" / "web" / "dist"
MAX_UPLOAD = 5 * 1024 * 1024
MAX_TEXT = 40_000


# ------------------------------------------------------------------ events


class EventBus:
    """Per-plan progress events: kept in memory so late SSE subscribers can replay them."""

    def __init__(self) -> None:
        self.history: dict[str, list[dict]] = {}
        self.subs: dict[str, set[asyncio.Queue]] = {}
        self.loop: asyncio.AbstractEventLoop | None = None
        self.lock = threading.Lock()

    def publish(self, plan_id: str, event: dict) -> None:
        event = {**event, "at": dt.datetime.now(dt.timezone.utc).isoformat()}
        with self.lock:
            self.history.setdefault(plan_id, []).append(event)
            del self.history[plan_id][:-200]
            subs = list(self.subs.get(plan_id, ()))
        for q in subs:
            if self.loop:
                self.loop.call_soon_threadsafe(q.put_nowait, event)

    def subscribe(self, plan_id: str) -> tuple[asyncio.Queue, list[dict]]:
        q: asyncio.Queue = asyncio.Queue()
        with self.lock:
            self.subs.setdefault(plan_id, set()).add(q)
            past = list(self.history.get(plan_id, []))
        return q, past

    def unsubscribe(self, plan_id: str, q: asyncio.Queue) -> None:
        with self.lock:
            self.subs.get(plan_id, set()).discard(q)


bus = EventBus()


@asynccontextmanager
async def lifespan(app: FastAPI):
    bus.loop = asyncio.get_running_loop()
    get_store()
    yield


app = FastAPI(title="TripMate Rehearsal", version="0.2.0", lifespan=lifespan)
origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(RateLimitExceeded)
async def _rate_limited(_: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"detail": exc.message}, headers={"Retry-After": str(exc.retry_after_seconds)})


def _limit(request: Request, user_id: str | None) -> None:
    check_rate_limit(request.client.host if request.client else "unknown", user_id)


# ------------------------------------------------------------------ helpers


def _plan_row(plan_id: str) -> dict:
    row = get_store().get_plan(plan_id)
    if not row:
        raise HTTPException(404, "No plan with that id.")
    return row


async def _editor(request: Request, plan_id: str) -> dict:
    """The plan row, if the caller may change it (owner, or holder of the edit token)."""
    row = _plan_row(plan_id)
    uid = await get_current_user_id(request)
    token = request.headers.get("X-Edit-Token", "")
    secret = (row.get("extras") or {}).get("edit_token", "")
    if (uid and row.get("owner_id") == uid) or (token and secret and hmac.compare_digest(token, secret)):
        return row
    raise HTTPException(403, "You can view this plan but not change it. Use the device that created it, or sign in as its owner.")


_learned: dict = {}


def _learned_factors() -> dict:
    """Road factors measured on real trips, recomputed when someone shares or withdraws times."""
    from services.engine.learn import aggregate

    if "value" not in _learned:
        _learned["value"] = aggregate(get_store().observations())
    return _learned["value"]


def _learning_changed() -> None:
    _learned.pop("value", None)


learning.set_source(_learned_factors)


def _world(row: dict) -> World:
    """The plan's world snapshot, with the latest factors learned from real trips."""
    world = World.model_validate(row.get("world") or {})
    world.learned = learning.current()
    return world


def _plan_from_row(row: dict) -> Plan:
    if not row.get("doc"):
        raise HTTPException(409, "This plan is still being read. Try again in a moment.")
    return Plan.model_validate(row["doc"])


def _with_squad(plan: Plan) -> Plan:
    """The plan with squad members' private caps added, for rehearsal only."""
    trs = get_store().travellers(plan.id)
    if not trs:
        return plan
    p = plan.model_copy(deep=True)
    group = [Traveller(id="group", name="Each person", budget_cap=plan.budget_pp)] if plan.budget_pp else []
    p.travellers = group + [Traveller(id=t["id"], name=t["name"], budget_cap=t["budget_cap"], must_dos=t["must_dos"],
                                      vetoes=t["vetoes"]) for t in trs]
    return p


SQUAD_MSG = "Costs more than one person in your squad said they can spend. They see the details on their own badge."


def _redact(result: dict) -> dict:
    """Remove squad members' budget amounts from a rehearsal before anyone sees it."""
    out = dict(result)
    bps = []
    for b in result.get("breakpoints", []):
        if b.get("rule_id") == "over_budget" and (b.get("traveller_id") or "").startswith("trv_"):
            b = {**b, "title": "Over someone's budget", "message": SQUAD_MSG, "evidence": [], "traveller_id": None}
        bps.append(b)
    out["breakpoints"] = bps
    return out


def _save_rehearsal(plan_id: str, res: RehearsalResult) -> dict:
    data = _redact(res.model_dump(mode="json"))
    rid = get_store().save_rehearsal(plan_id, data)
    return {"id": rid, **data}


def _rehearse_row(row: dict, refresh_world: bool = False, emit=None) -> tuple[Plan, dict, str]:
    plan = _plan_from_row(row)
    if refresh_world:
        state = agent_graph.rerun_from_plan(plan, row.get("world"), emit=emit)
        world = World.model_validate(state["world"])
        world.learned = learning.current()
        plan = Plan.model_validate(state["plan"])
        summary = state["summary"]
        get_store().set_world(row["id"], state["world"])
    else:
        world = _world(row)
        summary = None
    res = rehearse(_with_squad(plan), world)
    saved = _save_rehearsal(row["id"], res)
    if summary is None or get_store().travellers(plan.id):
        # Summarize the redacted result: the summary is shown on the share page too.
        summary = agent_graph.summarize(plan, RehearsalResult.model_validate({k: v for k, v in saved.items() if k != "id"}))
    extras = row.get("extras") or {}
    extras["summary"] = summary
    get_store().set_plan_extras(row["id"], extras)
    _refresh_badges(plan, res)
    return plan, saved, summary


def _public_plan(row: dict, include_source: bool = True) -> dict:
    extras = row.get("extras") or {}
    latest = get_store().latest_rehearsal(row["id"])
    return {
        "id": row["id"], "title": row["title"], "destination": row.get("destination"), "status": row["status"],
        "error": row.get("error"), "version": row["version"], "source_type": row["source_type"],
        "source_text": row.get("source_text") if include_source else None,
        "doc": row.get("doc"), "summary": extras.get("summary"), "parser": extras.get("parser"),
        "rehearsal_id": latest["id"] if latest else None, "score": latest["score"] if latest else None,
        "created_at": row["created_at"], "updated_at": row["updated_at"], "owned": bool(row.get("owner_id")),
    }


# -------------------------------------------------------------------- auth


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: Optional[str] = Field(default=None, max_length=60)


@app.post("/api/auth/register")
def register(body: Credentials):
    store = get_store()
    if store.user_by_email(body.email.lower()):
        raise HTTPException(409, "That email already has an account. Sign in instead.")
    uid = store.create_user(body.email.lower(), hash_password(body.password), name=body.name)
    return {"token": create_access_token(uid, body.email.lower()), "user": {"id": uid, "email": body.email.lower(), "name": body.name}}


@app.post("/api/auth/login")
def login(body: Credentials):
    user = get_store().user_by_email(body.email.lower())
    if not user or not user.get("password_hash") or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Wrong email or password.")
    return {"token": create_access_token(user["id"], user["email"]), "user": {"id": user["id"], "email": user["email"], "name": user.get("name")}}


@app.get("/api/auth/me")
async def me(user_id: str = Depends(require_user_id)):
    user = get_store().one("SELECT id, email, name FROM users WHERE id = ?", (user_id,))
    if not user:
        raise HTTPException(401, "Account not found.")
    return user


# ------------------------------------------------------------------- plans


@app.get("/api/health")
def health():
    from services.agents import llm

    return {"ok": True, "llm": llm.available(), "offline": os.getenv("TRIPMATE_OFFLINE") == "1",
            "db": "postgres" if get_store().pg else "sqlite"}


@app.get("/api/samples")
def samples():
    from services.tools.wikimedia import file_page, thumb_url

    photos_file = ROOT / "data" / "curated" / "sample_photos.json"
    photos = json.loads(photos_file.read_text()) if photos_file.exists() else {}
    out = []
    for p in sorted(SAMPLES.glob("*.json")):
        plan, world = load_sample(str(p))
        res = rehearse(plan, world)
        out.append({"id": p.stem, "title": plan.title, "destination": plan.destination, "origin": plan.origin,
                    "days": len(plan.days), "party_size": plan.party_size, "budget_pp": plan.budget_pp, "score": res.score,
                    "counts": res.counts, "text": (SAMPLES / f"{p.stem}.txt").read_text() if (SAMPLES / f"{p.stem}.txt").exists() else None,
                    "photo": ({"image": thumb_url(ph["file"], 900), "thumb": thumb_url(ph["file"], 500),
                               "page": file_page(ph["file"]), "of": ph["of"]} if (ph := photos.get(p.stem)) else None)})
    order = {"gokarna": 0}
    return sorted(out, key=lambda s: (order.get(s["id"], 1), s["id"]))


@app.get("/api/destinations")
def destinations():
    return [{"id": d["id"], "name": d["name"], "state": d.get("state"), "places": len(d.get("places", []))}
            for d in curated.load()["destinations"]]


class NewPlan(BaseModel):
    type: str = Field(pattern="^(vibe|text|sample)$")
    text: Optional[str] = Field(default=None, max_length=MAX_TEXT)
    sample: Optional[str] = Field(default=None, pattern="^[a-z0-9_-]{1,40}$")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    text = "\n".join((page.extract_text() or "") for page in reader.pages[:30])
    return text.strip()


def _run_intake_job(plan_id: str, job_id: str, text: str, kind: str) -> None:
    store = get_store()
    store.update_job(job_id, "running")

    def emit(ev: dict) -> None:
        bus.publish(plan_id, ev)

    try:
        state = agent_graph.run_intake(text, kind, plan_id, emit=emit)
        plan = Plan.model_validate(state["plan"])
        plan.id = plan_id
        store.save_plan_doc(plan_id, plan.model_dump(mode="json"), reason="parsed", world=state["world"], status="parsing", bump=False)
        if state.get("text") and kind == "vibe":
            store.execute("UPDATE plans SET source_text = ? WHERE id = ?", (state["text"], plan_id))
        res = RehearsalResult.model_validate(state["result"])
        saved = _save_rehearsal(plan_id, res)
        row = store.get_plan(plan_id)
        extras = row.get("extras") or {}
        extras.update(summary=state.get("summary"), parser=state.get("parser"))
        store.set_plan_extras(plan_id, extras)
        store.set_plan_status(plan_id, "ready")
        store.update_job(job_id, "done", result={"rehearsal_id": saved["id"], "score": saved["score"]})
        bus.publish(plan_id, {"type": "done", "plan_id": plan_id, "rehearsal_id": saved["id"], "score": saved["score"]})
    except Exception as e:  # noqa: BLE001
        logger.exception("intake failed for %s", plan_id)
        msg = str(e) if isinstance(e, ValueError) else "Something went wrong while reading this plan. Try again, or paste it as text."
        store.set_plan_status(plan_id, "error", msg)
        store.update_job(job_id, "error", result={"error": msg})
        bus.publish(plan_id, {"type": "error", "message": msg})


@app.post("/api/plans", status_code=201)
async def create_plan(request: Request):
    """JSON {type, text|sample}, or multipart with a file (PDF or .txt) and an optional type."""
    user_id = await get_current_user_id(request)
    _limit(request, user_id)
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("multipart/"):
        form = await request.form()
        f = form.get("file")
        if f is None or not hasattr(f, "read"):
            raise HTTPException(400, "Attach a PDF or text file as 'file'.")
        data = await f.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "That file is over 5 MB.")
        name = (getattr(f, "filename", "") or "").lower()
        if name.endswith(".pdf") or data[:4] == b"%PDF":
            try:
                text = await asyncio.to_thread(_extract_pdf, data)
            except Exception:  # noqa: BLE001
                raise HTTPException(400, "I couldn't read that PDF. Try copying its text instead.")
            kind = "pdf"
        else:
            text, kind = data.decode("utf-8", errors="replace"), "text"
        if len(text.strip()) < 20:
            raise HTTPException(400, "That file has almost no text I can read (scanned PDFs aren't supported yet).")
        body = NewPlan(type="text", text=text[:MAX_TEXT])
    else:
        try:
            body = NewPlan.model_validate(await request.json())
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, f"Send JSON like {{\"type\": \"text\", \"text\": \"...\"}}. ({e.__class__.__name__})")
        kind = body.type
    store = get_store()
    edit_token = secrets.token_urlsafe(24)
    if body.type == "sample":
        path = SAMPLES / f"{body.sample}.json"
        if not body.sample or not path.exists():
            raise HTTPException(404, "No sample with that name.")
        plan, world = load_sample(str(path))
        world.learned = learning.current()
        pid = new_id("pln")
        plan.id = pid
        store.create_plan(plan_id=pid, title=plan.title, source_type="sample", owner_id=user_id, status="ready",
                          source_text=(SAMPLES / f"{body.sample}.txt").read_text() if (SAMPLES / f"{body.sample}.txt").exists() else None,
                          doc=plan.model_dump(mode="json"), world=world.model_dump(mode="json"), destination=plan.destination,
                          start_date=plan.start_date.isoformat() if plan.start_date else None)
        store.set_plan_extras(pid, {"edit_token": edit_token})
        res = rehearse(plan, world)
        saved = _save_rehearsal(pid, res)
        store.set_plan_extras(pid, {"edit_token": edit_token, "summary": agent_graph.summarize(plan, res), "sample": body.sample})
        bus.publish(pid, {"type": "done", "plan_id": pid, "rehearsal_id": saved["id"], "score": saved["score"]})
        return {"id": pid, "edit_token": edit_token, "status": "ready", "rehearsal_id": saved["id"]}
    text = (body.text or "").strip()
    if len(text) < 8:
        raise HTTPException(400, "Tell me a bit more: a destination and how many days, or paste a plan.")
    title = re.sub(r"\s+", " ", text.split("\n")[0])[:80]
    pid = store.create_plan(title=title, source_type=kind, source_text=text, owner_id=user_id, status="parsing")
    store.set_plan_extras(pid, {"edit_token": edit_token})
    job = store.create_job(pid, "intake")
    asyncio.get_running_loop().run_in_executor(None, _run_intake_job, pid, job, text, kind)
    return {"id": pid, "edit_token": edit_token, "status": "parsing", "job_id": job, "stream": f"/api/plans/{pid}/stream"}


@app.get("/api/plans/{plan_id}/stream")
async def stream(plan_id: str, request: Request):
    row = _plan_row(plan_id)
    q, past = bus.subscribe(plan_id)

    async def gen():
        try:
            yield f"data: {json.dumps({'type': 'hello', 'status': row['status'], 'steps': agent_graph.STEPS})}\n\n"
            for ev in past:
                yield f"data: {json.dumps(ev)}\n\n"
            if row["status"] != "parsing" or any(e["type"] in ("done", "error") for e in past):
                if not any(e["type"] in ("done", "error") for e in past):
                    yield f"data: {json.dumps({'type': 'done' if row['status'] == 'ready' else 'error', 'message': row.get('error')})}\n\n"
                return
            while True:
                if await request.is_disconnected():
                    return
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"data: {json.dumps(ev)}\n\n"
                if ev["type"] in ("done", "error"):
                    return
        finally:
            bus.unsubscribe(plan_id, q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/plans")
async def list_plans(request: Request, ids: str = ""):
    uid = await get_current_user_id(request)
    store = get_store()
    want = [i for i in ids.split(",") if re.fullmatch(r"pln_[0-9a-f]{12}", i)][:50]
    rows = store.list_plans(owner_id=uid) if uid else []
    if want:
        seen = {r["id"] for r in rows}
        rows += [r for r in store.list_plans(ids=want) if r["id"] not in seen]
    return rows


@app.get("/api/plans/{plan_id}")
def get_plan(plan_id: str):
    return _public_plan(_plan_row(plan_id))


@app.get("/api/plans/{plan_id}/versions")
def plan_versions(plan_id: str):
    _plan_row(plan_id)
    return get_store().query("SELECT version, reason, created_at FROM plan_versions WHERE plan_id = ? ORDER BY version DESC", (plan_id,))


class PlanPatch(BaseModel):
    doc: Optional[dict] = None
    title: Optional[str] = Field(default=None, max_length=80)
    base_version: Optional[int] = None
    refresh_world: bool = True


@app.patch("/api/plans/{plan_id}")
async def patch_plan(plan_id: str, body: PlanPatch, request: Request):
    row = await _editor(request, plan_id)
    if body.base_version is not None and body.base_version != row["version"]:
        raise HTTPException(409, f"This plan changed (now version {row['version']}). Reload and try again.")
    plan = _plan_from_row(row)
    if body.doc is not None:
        try:
            plan = Plan.model_validate({**body.doc, "id": plan_id})
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, f"That plan doesn't validate: {e}")
    if body.title:
        plan.title = body.title
    store = get_store()
    store.save_plan_doc(plan_id, plan.model_dump(mode="json"), reason="edited")
    row = store.get_plan(plan_id)
    _, saved, summary = await asyncio.to_thread(_rehearse_row, row, body.refresh_world and body.doc is not None)
    return {"plan": _public_plan(store.get_plan(plan_id)), "rehearsal": saved}


@app.delete("/api/plans/{plan_id}", status_code=204)
async def delete_plan(plan_id: str, request: Request):
    await _editor(request, plan_id)
    get_store().delete_plan(plan_id)
    _learning_changed()


@app.post("/api/plans/{plan_id}/claim")
async def claim_plan(plan_id: str, request: Request, user_id: str = Depends(require_user_id)):
    await _editor(request, plan_id)
    get_store().claim_plan(plan_id, user_id)
    return {"ok": True}


@app.post("/api/plans/{plan_id}/rehearse")
async def rehearse_plan(plan_id: str, request: Request, refresh: bool = False):
    user_id = await get_current_user_id(request)
    _limit(request, user_id)
    row = _plan_row(plan_id)
    if refresh:
        await _editor(request, plan_id)
    _, saved, summary = await asyncio.to_thread(_rehearse_row, row, refresh)
    return {**saved, "summary": summary}


class AddPlace(BaseModel):
    day_index: int
    name: str = Field(min_length=1, max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    category: str = Field(default="sight", max_length=20)
    duration_min: int = Field(default=60, ge=10, le=480)
    opening_hours: Optional[str] = Field(default=None, max_length=200)
    entry_fee: Optional[float] = Field(default=None, ge=0, le=100000)
    osm_id: Optional[str] = Field(default=None, max_length=40)


class WhatIf(BaseModel):
    """Changes to try on a plan without saving it."""

    add: list[AddPlace] = Field(default_factory=list, max_length=10)  # places to fit into a day
    skip: list[str] = Field(default_factory=list, max_length=60)  # stop ids to leave out
    shift: dict[int, int] = Field(default_factory=dict, max_length=30)  # day index -> minutes (negative = earlier)
    extend: dict[str, int] = Field(default_factory=dict, max_length=60)  # stop id -> minutes added to the visit


def _apply_what_if(plan: Plan, w: WhatIf) -> Plan:
    from services.engine.models import Place, Stop, StopFlags
    from services.engine.operators import _fmt, _minutes, drop, insert_stop, shift_rest

    p = plan.model_copy(deep=True)
    for day_index, delta in w.shift.items():
        delta = max(-180, min(180, int(delta)))
        if not delta or not any(d.index == day_index for d in p.days):
            continue
        p = shift_rest(p, day_index, 0, delta)
        day = next(d for d in p.days if d.index == day_index)
        wake = _minutes(day.wake_time)
        if wake is not None:
            day.wake_time = _fmt(max(0, min(23 * 60 + 59, wake + delta)))
    for sid, delta in w.extend.items():
        found = p.find_stop(sid)
        if found:
            day, i = found
            day.stops[i].duration_min = max(10, min(720, day.stops[i].duration_min + int(delta)))
    for sid in w.skip:
        if p.find_stop(sid):
            p = drop(p, sid)
    for a in w.add:
        if not any(d.index == a.day_index for d in p.days):
            continue
        sid = "x" + hashlib.sha1(f"{a.day_index}|{a.name}|{a.lat:.5f}|{a.lon:.5f}".encode()).hexdigest()[:7]
        if p.find_stop(sid):
            continue
        outdoor = a.category in ("beach", "trek", "viewpoint", "falls", "fort")
        stop = Stop(id=sid, name=a.name, category=a.category, duration_min=a.duration_min, cost_pp=a.entry_fee,
                    place=Place(name=a.name, lat=a.lat, lon=a.lon, osm_id=a.osm_id, opening_hours=a.opening_hours,
                                entry_fee=a.entry_fee, resolved=True),
                    flags=StopFlags(outdoor=outdoor, optional=True), source_ref="Added from places nearby")
        p = insert_stop(p, a.day_index, stop)
    p.version = plan.version
    return p


@app.post("/api/plans/{plan_id}/what-if")
async def what_if(plan_id: str, body: WhatIf):
    """Rehearse a variation of the plan and return it; nothing is saved.

    Not rate-limited like the LLM routes: it is one deterministic rehearsal
    (about 2 ms) against the stored world, with bounded input. Adding a place
    also routes its new legs (cached), so the preview matches what saving does.
    """
    row = _plan_row(plan_id)
    base = _plan_from_row(row)
    changed = _apply_what_if(base, body)
    world = _world(row)
    if body.add:
        from services.agents.resolver import snapshot_world

        world = await asyncio.to_thread(snapshot_world, changed, curated.find_destination(changed.destination), world)
    res = await asyncio.to_thread(rehearse, _with_squad(changed), world)
    data = _redact(res.model_dump(mode="json"))
    return {"rehearsal": {"id": f"whatif_{row['version']}", "plan_id": plan_id, "plan_version": row["version"],
                          "current_version": row["version"], **data},
            "doc": changed.model_dump(mode="json")}


_leave_by_cache: dict[tuple, dict] = {}


@app.get("/api/plans/{plan_id}/leave-by")
async def plan_leave_by(plan_id: str):
    """For each stop, the latest you can leave without a later train, sunset or closing time slipping away."""
    from services.engine.slack import leave_by

    row = _plan_row(plan_id)
    key = (plan_id, row["version"], learning.stamp())
    if key not in _leave_by_cache:
        if len(_leave_by_cache) > 500:
            _leave_by_cache.clear()
        plan = _with_squad(_plan_from_row(row))
        world = _world(row)
        _leave_by_cache[key] = await asyncio.to_thread(leave_by, plan, world)
    return {"plan_version": row["version"], "stops": _leave_by_cache[key]}


@app.get("/api/plans/{plan_id}/checklist")
async def plan_checklist(plan_id: str):
    """"Before you go": bookings, packing and on-the-day reminders drawn from the rehearsal. No money amounts."""
    from services.engine.prep import checklist

    row = _plan_row(plan_id)
    plan = _with_squad(_plan_from_row(row))
    world = _world(row)
    res = await asyncio.to_thread(rehearse, plan, world)
    today = dt.datetime.now(dt.timezone(dt.timedelta(minutes=plan.tz_offset_min))).date()
    return {"plan_version": row["version"], "items": checklist(plan, res, world, today=today)}


_rain_cache: dict[tuple, list] = {}


def _rain_plans(plan: Plan, world: World, places: list[dict]) -> list[dict]:
    from services.agents.rainplan import judge, rain_plans
    from services.agents.resolver import snapshot_world

    base = rehearse(plan, world)
    out = []
    for rp in rain_plans(plan, world, places):
        # Route the swapped-in stop for real before offering it, as saving would.
        changed = Plan.model_validate(rp["doc"])
        w2 = snapshot_world(changed, curated.find_destination(changed.destination), world)
        res, fresh = judge(plan, w2, base, rp["day_index"], changed)
        if any(b.severity == "red" for b in fresh):
            continue
        rp["score_after"] = res.score
        rp["new_problems"] = [{"title": b.title, "severity": b.severity, "message": b.message} for b in fresh]
        out.append(rp)
    return out


@app.get("/api/plans/{plan_id}/rain-plans")
async def plan_rain_plans(plan_id: str):
    """For each day, a rehearsed swap of its main outdoor stop for a sheltered place nearby."""
    row = _plan_row(plan_id)
    media = (row.get("extras") or {}).get("media") or {}
    key = (plan_id, row["version"], media.get("fetched_at"), learning.stamp())
    if key not in _rain_cache:
        if len(_rain_cache) > 300:
            _rain_cache.clear()
        plan = _with_squad(_plan_from_row(row))
        world = _world(row)
        _rain_cache[key] = await asyncio.to_thread(_rain_plans, plan, world, media.get("places") or [])
    plans = _rain_cache[key]
    return {"plan_version": row["version"], "places_ready": bool(media), "plans": plans}


# ------------------------------------------------- weather day swaps


_swap_cache: dict[tuple, list] = {}


def _day_swaps(plan: Plan, world: World) -> list[dict]:
    from services.agents.resolver import snapshot_world
    from services.engine.dayswap import day_swaps, wet_hours

    base = rehearse(plan, world)
    out = []
    for sw in day_swaps(plan, world, base):
        # Route the changed legs for real before offering it, as saving would.
        changed = Plan.model_validate(sw["doc"])
        w2 = snapshot_world(changed, curated.find_destination(changed.destination), world)
        res = rehearse(changed, w2)
        reds = {(b.rule_id, b.stop_id) for b in base.breakpoints if b.severity == "red"}
        if any((b.rule_id, b.stop_id) not in reds for b in res.breakpoints if b.severity == "red"):
            continue
        after = sum(wet_hours(res).values())
        if after > sw["wet_before_h"] - 0.5:
            continue
        sw.update(score_after=res.score, wet_after_h=round(after, 1))
        out.append(sw)
        if len(out) == 2:
            break
    return out


@app.get("/api/plans/{plan_id}/day-swaps")
async def plan_day_swaps(plan_id: str):
    """When rain is forecast while you'd be outdoors: rehearsed moves of stops between days that keep you drier."""
    row = _plan_row(plan_id)
    world = _world(row)
    key = (plan_id, row["version"], world.snapshot_at, learning.stamp())
    if key not in _swap_cache:
        if len(_swap_cache) > 300:
            _swap_cache.clear()
        plan = _with_squad(_plan_from_row(row))
        _swap_cache[key] = await asyncio.to_thread(_day_swaps, plan, world)
    forecast = any(series.hours for series in world.weather)
    return {"plan_version": row["version"], "forecast": forecast, "swaps": _swap_cache[key]}


# ------------------------------------------------------------ compare


@app.get("/api/compare")
async def compare_plans(a: str, b: str):
    """Two plans rehearsed side by side. No money amounts."""
    from services.engine.compare import compare

    if a == b:
        raise HTTPException(400, "Pick two different plans.")
    rows = [_plan_row(a), _plan_row(b)]
    if any(r["status"] != "ready" for r in rows):
        return {"ready": False, "status": {r["id"]: r["status"] for r in rows}}
    plans = [_plan_from_row(r) for r in rows]
    results = [await asyncio.to_thread(rehearse, _with_squad(p), _world(r)) for p, r in zip(plans, rows)]
    out = compare(plans[0], results[0], plans[1], results[1])
    return {"ready": True, **out}


# --------------------------------------------------- learn from real trips


@app.get("/api/plans/{plan_id}/review")
async def plan_review(plan_id: str, request: Request):
    """Planned vs rehearsed vs what really happened, from Live mode check-ins. Editors only: it's where you were."""
    from services.engine.learn import review

    row = await _editor(request, plan_id)
    store = get_store()
    checkins = store.checkins(plan_id)
    if not checkins:
        return {"checkins": 0, "stops": [], "legs": [], "shared": 0, "learned": {}}
    plan = _plan_from_row(row)
    world = _world(row)
    res = await asyncio.to_thread(rehearse, plan, world)
    out = review(plan, world, res, checkins)
    learned = {k: v.model_dump() for k, v in world.learned.items()}
    return {"checkins": len(checkins), **out, "shared": len(store.observations(plan_id)), "learned": learned}


@app.post("/api/plans/{plan_id}/learn")
async def plan_learn(plan_id: str, request: Request):
    """Share this trip's measured travel times (road type and minutes only) to improve everyone's estimates."""
    from services.engine.learn import review

    row = await _editor(request, plan_id)
    store = get_store()
    plan = _plan_from_row(row)
    world = _world(row)
    res = await asyncio.to_thread(rehearse, plan, world)
    legs = review(plan, world, res, store.checkins(plan_id))["legs"]
    if not legs:
        raise HTTPException(400, "No travel times to share yet: check in at two stops in a row with Live mode first.")
    store.set_observations(plan_id, legs)
    _learning_changed()
    learned = {k: v.model_dump() for k, v in learning.current().items()}
    return {"shared": len(legs), "learned": learned}


@app.delete("/api/plans/{plan_id}/learn")
async def plan_unlearn(plan_id: str, request: Request):
    await _editor(request, plan_id)
    get_store().set_observations(plan_id, [])
    _learning_changed()
    return {"shared": 0, "learned": {k: v.model_dump() for k, v in learning.current().items()}}


_places_jobs: set[str] = set()
_places_lock = threading.Lock()
PLACES_RETRY_S = 30 * 60


def _build_places(plan_id: str, plan: Plan) -> None:
    from services.agents import places

    try:
        out = places.build(plan)
        if out["failed_all"]:
            return
        row = get_store().get_plan(plan_id)
        if row:
            extras = row.get("extras") or {}
            extras["media"] = out
            get_store().set_plan_extras(plan_id, extras)
    except Exception:  # noqa: BLE001
        logger.exception("places lookup failed for %s", plan_id)
    finally:
        with _places_lock:
            _places_jobs.discard(plan_id)


@app.get("/api/plans/{plan_id}/places")
def plan_places(plan_id: str):
    """Photos of the plan's stops and well-known places nearby, from Wikimedia and OpenStreetMap.

    Looked up once in the background and kept with the plan; poll while status is "pending".
    """
    from services.agents import places
    from services.agents.resolver import offline

    row = _plan_row(plan_id)
    plan = _plan_from_row(row)
    cached = (row.get("extras") or {}).get("media")
    if offline():
        return {"status": "off", "stops": {}, "places": [], **({k: cached[k] for k in ("stops", "places", "credit")} if cached else {})}
    key = places.plan_key(plan)
    fresh = bool(cached and cached.get("key") == key)
    stale_partial = bool(fresh and not cached.get("complete") and
                         (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(cached["fetched_at"])).total_seconds() > PLACES_RETRY_S)
    if fresh and not stale_partial:
        return {"status": "ready", **cached}
    with _places_lock:
        if plan_id not in _places_jobs:
            _places_jobs.add(plan_id)
            threading.Thread(target=_build_places, args=(plan_id, plan), daemon=True).start()
    if cached:
        return {"status": "refreshing", **cached}
    return {"status": "pending", "stops": {}, "places": []}


@app.get("/api/rehearsals/{rehearsal_id}")
def get_rehearsal(rehearsal_id: str):
    row = get_store().get_rehearsal(rehearsal_id)
    if not row:
        raise HTTPException(404, "No rehearsal with that id.")
    plan_row = get_store().get_plan(row["plan_id"])
    return {"id": row["id"], "plan_id": row["plan_id"], "created_at": row["created_at"],
            "current_version": plan_row["version"] if plan_row else None,
            "summary": ((plan_row or {}).get("extras") or {}).get("summary"), **row["result"]}


# ------------------------------------------------------------------- fixes


class FixRequest(BaseModel):
    breakpoint_id: str


def _load_for_fix(rehearsal_id: str) -> tuple[dict, dict, Plan, World, RehearsalResult]:
    store = get_store()
    reh = store.get_rehearsal(rehearsal_id)
    if not reh:
        raise HTTPException(404, "No rehearsal with that id.")
    row = _plan_row(reh["plan_id"])
    if row["version"] != reh["plan_version"]:
        raise HTTPException(409, "The plan changed since this rehearsal. Rehearse again first.")
    plan = _with_squad(_plan_from_row(row))
    world = _world(row)
    # Score candidate fixes on real roads: a reorder or day move creates legs the plan never had.
    if add_pair_routes(plan, world):
        get_store().set_world(row["id"], world.model_dump(mode="json"))
    return reh, row, plan, world, rehearse(plan, world)


@app.post("/api/rehearsals/{rehearsal_id}/fixes")
async def propose(rehearsal_id: str, body: FixRequest, request: Request):
    _limit(request, await get_current_user_id(request))
    reh, row, plan, world, res = _load_for_fix(rehearsal_id)
    if not any(b.id == body.breakpoint_id for b in res.breakpoints):
        raise HTTPException(404, "That breakpoint isn't in this rehearsal.")
    thread = f"{rehearsal_id}:{body.breakpoint_id}"
    cfg = {"configurable": {"thread_id": thread}}

    def run():
        return repair_graph().invoke({"plan": plan.model_dump(mode="json"), "world": world.model_dump(mode="json"),
                                      "result": res.model_dump(mode="json"), "breakpoint_id": body.breakpoint_id}, cfg)

    out = await asyncio.to_thread(run)
    state = repair_graph().get_state(cfg).values
    fixes = state.get("fixes") or []
    for f in fixes:
        doc = state["fix_plans"][f["id"]]
        doc["travellers"] = _plan_from_row(row).model_dump(mode="json")["travellers"]
        get_store().save_fix(fix_id=f["id"], rehearsal_id=rehearsal_id, breakpoint_id=body.breakpoint_id, operator=f["operator"],
                             summary=f["summary"], diff=f["diff"], score_gain=f["score_gain"], plan_doc=doc)
        get_store().execute("UPDATE fixes SET status = ? WHERE id = ?", (f"thread:{thread}", f["id"]))
    return {"breakpoint_id": body.breakpoint_id, "fixes": fixes,
            "message": None if fixes else "No small change fixes this without breaking something else. Try editing the plan by hand."}


@app.post("/api/rehearsals/{rehearsal_id}/fix-all")
async def propose_fix_all(rehearsal_id: str, request: Request):
    _limit(request, await get_current_user_id(request))
    reh, row, plan, world, res = _load_for_fix(rehearsal_id)
    out = await asyncio.to_thread(fix_all, plan, world)
    if not out.applied:
        return {"fix": None, "steps": [], "message": "No verified fixes for the red breakpoints."}
    fid = "fix_all_" + secrets.token_hex(5)
    doc = out.plan.model_dump(mode="json")
    doc["travellers"] = _plan_from_row(row).model_dump(mode="json")["travellers"]
    # One before/after per day, from the plan as it is to the plan after every step.
    diff = repair_diff(plan, res, out.plan, out.result)
    steps = [{"summary": a.summary, "operator": a.operator, "score_before": a.score_before, "score_after": a.score_after} for a in out.applied]
    get_store().save_fix(fix_id=fid, rehearsal_id=rehearsal_id, breakpoint_id="*", operator="fix_all",
                         summary=" ".join(s["summary"] for s in steps), diff=diff, score_gain=out.result.score - res.score, plan_doc=doc)
    return {"fix": {"id": fid, "score_before": res.score, "score_after": out.result.score, "steps": steps,
                    "diff": diff, "after_counts": out.result.counts}}


@app.post("/api/fixes/{fix_id}/apply")
async def apply_fix(fix_id: str, request: Request):
    store = get_store()
    fix = store.get_fix(fix_id)
    if not fix:
        raise HTTPException(404, "No fix with that id.")
    reh = store.get_rehearsal(fix["rehearsal_id"])
    row = await _editor(request, reh["plan_id"])
    if row["version"] != reh["plan_version"]:
        raise HTTPException(409, "The plan changed since this fix was proposed. Rehearse again for fresh fixes.")
    status = fix.get("status") or ""
    doc = fix["plan_doc"]
    if status.startswith("thread:"):
        from langgraph.types import Command

        cfg = {"configurable": {"thread_id": status.split(":", 1)[1]}}
        try:
            snap = repair_graph().get_state(cfg)
            if snap.next:
                final = await asyncio.to_thread(repair_graph().invoke, Command(resume=fix_id), cfg)
                if final.get("applied_plan"):
                    doc = {**final["applied_plan"], "travellers": doc.get("travellers", [])}
        except Exception as e:  # noqa: BLE001
            logger.info("repair thread not resumable (%s); applying stored fix", e)
    store.save_plan_doc(row["id"], {**doc, "id": row["id"]}, reason=f"fix: {fix['summary'][:120]}")
    store.set_fix_status(fix_id, "applied")
    # New legs were timed from the route table; fetch their road shapes so the map follows the road.
    fixed = store.get_plan(row["id"])
    world = _world(fixed)
    if await asyncio.to_thread(upgrade_table_routes, _plan_from_row(fixed), world):
        store.set_world(row["id"], world.model_dump(mode="json"))
    _, saved, summary = await asyncio.to_thread(_rehearse_row, store.get_plan(row["id"]))
    return {"plan": _public_plan(store.get_plan(row["id"])), "rehearsal": {**saved, "summary": summary}}


# ------------------------------------------------------------------- squad


def _badge(plan: Plan, res: RehearsalResult, t: dict) -> dict:
    spend = max(res.spend_pp.values()) if res.spend_pp else 0.0
    cap = t.get("budget_cap")
    if not cap:
        budget = "unknown"
    elif spend <= 0.9 * cap:
        budget = "fits"
    elif spend <= cap:
        budget = "tight"
    else:
        budget = "over"
    names = [(s.name.lower(), s.category.lower()) for d in plan.days for s in d.stops]

    def hit(text: str) -> bool:
        w = text.lower().strip()
        return bool(w) and any(w in n or w == c or (len(w) > 4 and w.rstrip("s") in n) for n, c in names)

    must = [{"text": m, "met": hit(m)} for m in t.get("must_dos") or []]
    veto = [{"text": v, "conflict": hit(v)} for v in t.get("vetoes") or []]
    overall = "clash" if budget == "over" or any(v["conflict"] for v in veto) else (
        "tight" if budget == "tight" or any(not m["met"] for m in must) else "fits")
    return {"overall": overall, "budget": budget, "must_dos": must, "vetoes": veto}


def _refresh_badges(plan: Plan, res: RehearsalResult) -> None:
    store = get_store()
    for t in store.travellers(plan.id):
        store.update_traveller_badge(t["id"], _badge(plan, res, t))


@app.post("/api/plans/{plan_id}/share")
async def share(plan_id: str, request: Request):
    await _editor(request, plan_id)
    token = get_store().create_share(plan_id)
    return {"token": token, "path": f"/s/{token}"}


def _share_row(token: str) -> dict:
    pid = get_store().resolve_share(token)
    if not pid:
        raise HTTPException(404, "This share link doesn't exist or has expired.")
    return _plan_row(pid)


@app.get("/api/share/{token}")
def get_share(token: str):
    row = _share_row(token)
    latest = get_store().latest_rehearsal(row["id"])
    squad = [{"id": t["id"], "name": t["name"], "badge": {k: v for k, v in (t["badge"] or {}).items()}}
             for t in get_store().travellers(row["id"])]
    doc = dict(row.get("doc") or {})
    doc["travellers"] = []
    return {"plan": {**_public_plan(row, include_source=False), "doc": doc},
            "rehearsal": {"id": latest["id"], **_redact(latest["result"])} if latest else None,
            "squad": squad}


class Joiner(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    budget_cap: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    must_dos: list[str] = Field(default_factory=list, max_length=8)
    vetoes: list[str] = Field(default_factory=list, max_length=8)


@app.post("/api/share/{token}/travellers", status_code=201)
async def join(token: str, body: Joiner, request: Request):
    _limit(request, await get_current_user_id(request))
    row = _share_row(token)
    plan = _plan_from_row(row)
    world = _world(row)
    res = rehearse(plan, world)
    t = {"budget_cap": body.budget_cap, "must_dos": [m.strip()[:60] for m in body.must_dos if m.strip()],
         "vetoes": [v.strip()[:60] for v in body.vetoes if v.strip()]}
    badge = _badge(plan, res, t)
    tid = get_store().add_traveller(row["id"], body.name.strip(), body.budget_cap, t["must_dos"], t["vetoes"], badge)
    # The squad now counts in the plan's rehearsal (with amounts redacted).
    _rehearse_row(get_store().get_plan(row["id"]))
    spend = max(res.spend_pp.values()) if res.spend_pp else 0.0
    private = {"spend_pp": round(spend), "budget_cap": body.budget_cap,
               "over_by": round(spend - body.budget_cap) if body.budget_cap and spend > body.budget_cap else 0}
    return {"traveller_id": tid, "badge": badge, "private": private}


# -------------------------------------------------------------------- live


class CheckIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    at: Optional[dt.datetime] = None


@app.post("/api/plans/{plan_id}/live/checkin")
async def checkin(plan_id: str, body: CheckIn, request: Request):
    row = await _editor(request, plan_id)
    plan = _plan_from_row(row)
    world = _world(row)
    tz = dt.timezone(dt.timedelta(minutes=plan.tz_offset_min))
    at = body.at.astimezone(tz).replace(tzinfo=None) if body.at and body.at.tzinfo else (
        body.at or dt.datetime.now(tz).replace(tzinfo=None))
    get_store().add_checkin(plan_id, body.lat, body.lon, at.isoformat())
    out = await asyncio.to_thread(replan, plan, world, body.lat, body.lon, at)
    if out.get("result"):
        out["result"] = _redact(out["result"])
    if out.get("fixed_result"):
        out["fixed_result"] = _redact(out["fixed_result"])
    return out


@app.post("/api/plans/{plan_id}/replay", status_code=501)
def replay(plan_id: str):
    _plan_row(plan_id)
    raise HTTPException(501, "Replay video rendering isn't built yet. The rehearsal theater can play the trip in the browser instead.")


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = get_store().get_job(job_id)
    if not job:
        raise HTTPException(404, "No job with that id.")
    return job


# ---------------------------------------------------------------- web app

import mimetypes  # noqa: E402

mimetypes.add_type("text/javascript", ".mjs")  # MapLibre's worker is an ES module
mimetypes.add_type("application/manifest+json", ".webmanifest")

if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        f = (WEB_DIST / path).resolve()
        if path and f.is_file() and WEB_DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(WEB_DIST / "index.html")


def run() -> None:  # pragma: no cover
    import uvicorn

    uvicorn.run("services.api.main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))


__all__ = ["app", "Any"]
