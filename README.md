# TripMate Rehearsal

Rehearse a trip before you take it. Paste the plan a chatbot gave you, upload a PDF,
or describe the trip in a line. TripMate runs it minute by minute against opening
hours, real roads, sunrise and sunset, the weather, your budget, meals and how tired
you'll be, then shows where it breaks and tests every fix before suggesting it.

```
$ tripmate rehearse samples/gokarna.json
Gokarna beach trek weekend  ·  v1  ·  Reality Score 15  ·  data confidence 100%
red 3  amber 1  tip 1  ·  rehearsed in 3 ms

Day 1 · Sat 12 Dec
   3:10 pm – 4:10 pm  Mahabaleshwar Temple
      ● RED   Closed on arrival: Closed at 3:10 pm; reopens 5 pm.
Day 2 · Sun 13 Dec
   9:50 am – 11:50 am Yana Caves
      ● RED   Ghat road: 2 h 10 min, not 50 min: Breakfast at the homestay → Yana Caves
              takes 2 h 10 min; the plan allows 50 min. You arrive 9:50 am, not 8:50 am.
   ...

$ tripmate rehearse samples/gokarna.json --fix-all     # Reality Score 15 → 90
```

## What it does

- **Rehearsal theater.** A map that plays the trip back (1 hour of trip time every
  2 seconds), with a sky clock, spend/walking/awake meters, and every breakpoint
  pinned where and when it happens. Playback stops at each red.
- **Breakpoints.** Red means it breaks, amber means it's tight, a tip is worth knowing.
  Each comes with its evidence: the opening hours, the route, the forecast. See
  [docs/rule-catalogue.md](docs/rule-catalogue.md).
- **Reality Score.** `max(0, 100 − 25 × red − 8 × amber − 2 × tip)`, shown with how
  much of the data was verified.
- **Verified fixes.** Each suggested fix is rehearsed again and shown only if it
  removes the problem without creating a new red. You see a before/after diff and
  approve it. Fix all repeats this for up to 3 rounds.
- **Squad.** Share a link. Friends add a private budget cap, must-dos and vetoes, and
  everyone sees fit badges. Nobody sees anyone else's budget.
- **Live mode.** On the trip, tap "I'm here". The rest of the day is rehearsed again
  from where you are, with fixes for running late. Installable as a PWA.

## Run it locally

Needs Python 3.11+ with [uv](https://docs.astral.sh/uv/), and Node 22+.

```bash
uv sync
```

```bash
npm --prefix apps/web ci && npm --prefix apps/web run build
```

```bash
uv run uvicorn services.api.main:app --port 8000
```

Open http://localhost:8000. With no `DATABASE_URL` it uses SQLite at
`data/tripmate-dev.db`. For frontend work, run `npm --prefix apps/web run dev` and
open http://localhost:5173 (it proxies `/api` to port 8000).

### Configuration

Put these in `.env` (all optional):

| Variable | What it does |
|---|---|
| `GROQ_API_KEY` | LLM parsing and drafting (`openai/gpt-oss-120b`, falling back to `openai/gpt-oss-20b`; override with `TRIPMATE_LLM_MODEL` and `TRIPMATE_LLM_FALLBACK`). Without it, a heuristic parser is used. |
| `JWT_SECRET` | Signs login tokens. Without it, a random secret is made per process and logins don't survive a restart. |
| `DATABASE_URL` | Postgres. Leave empty for SQLite. |
| `OSRM_URL` | Your own OSRM server. Defaults to the public demo, throttled to 1 request a second. |
| `REDIS_URL` | Shares rate limits across API processes. |
| `TRIPMATE_OFFLINE=1` | No network calls (curated data and straight-line routes only). |
| `TRIPMATE_LLM=off` | Never call an LLM. |
| `TRIPMATE_USER_AGENT` | User agent for OpenStreetMap services. Set it to something that identifies your deployment. |

## Run everything with Docker

```bash
./infra/osrm/prepare.sh
```

```bash
docker compose -f infra/docker-compose.yml up --build
```

This starts the API (which serves the web app), Postgres, Redis and OSRM. The prepare
script downloads the southern India road graph once (about 400 MB; set `REGION_URL`
for another Geofabrik extract).

## Deploy to Render

`render.yaml` describes one Docker web service built from the `Dockerfile`: the API, which
also serves the web app. In Render, choose **New > Blueprint**, pick this repository and
branch, then fill in `DATABASE_URL` (a Postgres connection string) and, optionally,
`GROQ_API_KEY`. Render generates `JWT_SECRET`. On the free plan the service sleeps
when idle, so the first visit after a while takes about a minute to load.

## Test and benchmark

```bash
uv run pytest
```

```bash
uv run tripmate benchmark
```

Tests and the benchmark run offline against frozen world snapshots. The benchmark
reports per-rule precision and recall, how often Fix all clears every red, and
latency. Its current labelled set is small and was labelled by the engine's author;
see [docs/benchmark.md](docs/benchmark.md) for what that does and doesn't show.

## Layout

See [docs/architecture.md](docs/architecture.md).

```
apps/web          React app
services/api      FastAPI
services/agents   LangGraph intake and repair, live replanner
services/engine   Simulator, rules, score, repair, CLI
services/tools    OSRM, Open-Meteo, sun, geocoding, Overpass, curated data
services/worker   Benchmark
data              Curated places, sample plans, benchmark cases
infra             docker-compose, OSRM
```

## Data

Maps © OpenStreetMap contributors, tiles by OpenFreeMap. Routing by OSRM. Weather by
Open-Meteo. Geocoding by Nominatim and Photon.

## License

See [LICENSE](LICENSE).
