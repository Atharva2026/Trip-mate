# Architecture

TripMate Rehearsal takes a trip plan (pasted text, a PDF, or a one-line description),
runs it minute by minute against the real world, and shows where it breaks.

```
apps/web            React 19 + Vite + TypeScript + Tailwind 4 (the rehearsal theater, squad, live mode)
services/api        FastAPI: REST + SSE, auth, storage
services/agents     LangGraph intake and repair graphs, live replanner, LLM wrapper
services/engine     Deterministic simulator, rules, score, repair operators, CLI
services/tools      Data sources: OSRM, Open-Meteo, NOAA sun, Nominatim/Photon, Overpass, curated layer
services/worker     Benchmark harness
data/curated        Hand-checked places (hours, fees, road types) for the launch destinations
data/samples        Five plans with frozen world snapshots and labels
infra               docker-compose (API, Postgres, Redis, OSRM) and the OSRM prepare script
```

## The flow

```
text / PDF / vibe
   │
   ▼
intake graph (LangGraph, progress streamed over SSE)
   intake → drafter (vibes only) → parser → resolver → transport → stay → world → engine → narrator
   │                                   │          │                       │
   │                     LLM or heuristic   curated, then          OSRM routes + forecast,
   │                     parser (offline)   Nominatim/Photon       frozen into a World snapshot
   │                                        + Overpass
   ▼
Plan (versioned JSON) + World snapshot ──► engine.rehearse ──► RehearsalResult
                                                                 breakpoints, score, timeline,
                                                                 path (for the map), meters
   │
   ▼
repair graph: propose → approval (interrupt) → apply
   candidates from typed operators, each re-rehearsed and kept only if it works
```

**The engine is deterministic.** Given a Plan and a World snapshot it never touches
the network or an LLM, so tests, the benchmark and the CLI run offline and every
breakpoint can be reproduced. LLMs only read text (parser, drafter, extra repair
ideas); the engine decides whether anything works.

**World snapshot.** Routes, weather and place facts are fetched once at intake and
stored with the plan. Re-rehearsing after an edit reuses the snapshot unless you ask
to refresh it.

## Storage

`services/api/store.py` uses Postgres when `DATABASE_URL` is set, SQLite otherwise.
Tables: users, plans, plan_versions, travellers, rehearsals, breakpoints, fixes,
share_links, live_checkins, jobs, places. Days, stops and legs live inside the plan's
versioned JSON document rather than in tables of their own (the blueprint lists them
separately); every saved version is kept in plan_versions.

Editing is allowed to the plan's owner (JWT bearer token) or, for plans made without
an account, to whoever holds its edit token (`X-Edit-Token`). Applying a fix checks the
plan version and returns 409 if the plan changed since the rehearsal.

## Squad privacy

Squad members join through a share link and can give a private budget cap, must-dos
and vetoes. Caps are added to the plan for rehearsal only. Before any rehearsal is
stored or returned, over-budget breakpoints for squad members are rewritten to
"Over someone's budget" with no amounts, and the plan summary is written from that
redacted result. Each member sees their own numbers once, in the join response.
Everyone else sees fit badges only.

## Live mode

`POST /api/plans/{id}/live/checkin` with a position (and optionally a time) inserts a
"You are here" stop, re-rehearses the rest of the day, and runs Fix all on it. The
web app's live page is a PWA (manifest + service worker that caches the app shell).

## What's not built

- `POST /api/plans/{id}/replay` returns 501. Replay needs GPS traces from a finished
  trip, and there is no recorder yet.
- Intake jobs run in the API's thread pool, not a separate worker process. Redis is
  used for rate limits across API processes; there is no job queue yet.
- The benchmark has a 5-plan development set, not the 100 independently labelled
  itineraries the blueprint calls for. See docs/benchmark.md.
