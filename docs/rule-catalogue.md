# Rule catalogue

Every breakpoint comes from one rule: a pure function of the simulated trace
(`services/engine/rules.py`). Rules never call the network or an LLM, so the same
plan and world snapshot always give the same breakpoints.

Severity is always shown as an icon plus a colour, never colour alone.

| Rule | Severity | Fires when | Evidence shown |
|---|---|---|---|
| `closed_on_arrival` | Red | You arrive outside the place's opening hours and would wait more than an hour, or it doesn't open that day | Parsed OSM `opening_hours` and its source |
| `closing_soon` | Amber | The place closes before your planned visit ends | Opening hours, minutes you actually get |
| `impossible_leg` | Red | Real travel time beats the time the plan allows (stated, or implied by the gap between stops) by over 25% and at least 15 min | OSRM route (or straight-line estimate), road factor, mode buffer, the plan's claim |
| `missed_departure` | Red | You reach a bus, train, ferry or flight after it leaves | Departure time, your arrival |
| `missed_sun` | Red | You reach a sunrise or sunset stop less than 15 min before the moment | NOAA sun times for that date and place |
| `rain_risk` | Amber | An outdoor stop overlaps hours with 60% or more chance of rain | Open-Meteo hourly forecast (only within its 16-day window) |
| `heat_risk` | Amber | An outdoor stop overlaps hours at 35 °C or more | Open-Meteo forecast |
| `over_budget` | Red | Running spend per person passes the group budget, or a squad member's private cap | Itemised spend: stops, legs, stays |
| `fatigue` | Amber | More than 15 km on foot in a day, or more than 16 h awake | Walking distance and wake time |
| `meal_gap` | Amber | More than 5 h between meals while awake | The two meals and the gap |
| `booking_needed` | Tip | A stop or leg usually needs advance booking (overnight buses, rafting, entry slots) | Curated data or the plan's own wording |
| `backtracking` | Tip | Reordering sights within their block (between meals, sun moments, events and fixed stops) saves over 30 min, and the reordered day rehearses with no more problems | Travel time as planned vs reordered |
| `unverified` | Tip | Location, opening hours (where they matter) or price couldn't be found | What's missing |

## Travel time

```
arrival = departure + routing minutes × road factor + mode buffer
```

| Road | Factor | Mode | Buffer |
|---|---|---|---|
| Highway | 1.05 | Walk | 0 min |
| City | 1.15 (1.3 at 8–10 am and 5–8 pm) | Cab | 10 min |
| Village | 1.2 | Car, scooter | 5 min |
| Ghat | 1.6 | Bus | 20 min |
| Hill | 1.8 | Train, ferry | 15 min |
| | | Flight | 90 min |

Routing comes from OSRM. Without coordinates or a route, the engine falls back to
straight-line distance × a detour factor at a typical speed, and says so in the
evidence.

## Score

```
Reality Score = max(0, 100 − 25 × red − 8 × amber − 2 × tip)
```

Shown with data confidence: the share of stops whose location, hours (where they
matter) and price were verified.

## Repair

For each breakpoint, `services/engine/repair.py` proposes candidates with typed
operators: shift a time, shift a block, reorder, drop, move to another day, swap
for an alternative, change mode. Each candidate is rehearsed again. It is kept only
if the target breakpoint is gone and no new red appears. Survivors are ranked by
`score gain − 12 × stops dropped − 0.5 × size of the change`. Fix all applies the
best verified fix, rehearses, and repeats, for at most 3 rounds.
