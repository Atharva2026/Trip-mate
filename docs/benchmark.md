# Benchmark

`tripmate benchmark` scores the engine against labelled plans: per-rule precision
and recall, how often Fix all clears every red, and latency.

```
tripmate benchmark                         # data/samples and data/benchmark
tripmate benchmark data/benchmark --no-tips --json report.json
```

## What the numbers mean, and don't

The current set is a **5-plan development set** (`data/samples/*.json`, 19 labels).
The labels were written by the same person who tuned the rules, against frozen world
snapshots. So treat 100% recall as "the engine catches what it was built to catch",
not as evidence of how it does on plans it hasn't seen.

The blueprint's target is 100 itineraries labelled by people who didn't build the
engine. That set doesn't exist yet. To add one, drop a JSON file in `data/benchmark/`:

```json
{
  "plan":  { ...Plan... },
  "world": { ...World snapshot, so the run is offline... },
  "labels": [
    {"rule_id": "closed_on_arrival", "stop_id": "d1s6", "why": "Temple closes 12:30-17:00"},
    {"rule_id": "meal_gap", "stop_id": null, "day_index": 1, "why": "Lunch at 5 pm"}
  ]
}
```

Build the plan and world with `tripmate rehearse --json` or `services/tools/build_samples.py`.
A prediction matches a label when the rule matches and it points at the same stop
(or the same day, for day-level labels). Each label matches at most once.

## Latest run (dev set, 5 plans)

Overall precision 86%, recall 100% (tp 19, fp 3, fn 0).

| Rule | Precision | Recall | TP | FP | FN |
|---|---|---|---|---|---|
| `backtracking` | 0% | n/a | 0 | 3 | 0 |
| `booking_needed` | 100% | 100% | 4 | 0 | 0 |
| `closed_on_arrival` | 100% | 100% | 3 | 0 | 0 |
| `closing_soon` | 100% | 100% | 1 | 0 | 0 |
| `impossible_leg` | 100% | 100% | 2 | 0 | 0 |
| `meal_gap` | 100% | 100% | 6 | 0 | 0 |
| `missed_departure` | 100% | 100% | 1 | 0 | 0 |
| `missed_sun` | 100% | 100% | 1 | 0 | 0 |
| `over_budget` | 100% | 100% | 1 | 0 | 0 |

The 1 rule(s) with false positives are reorder tips that the labels don't
include. They are verified by re-rehearsing the reordered day, so they may be
missing labels rather than mistakes; a second reviewer should decide.

Fix all cleared every red in 4 of 4 plans that had one. Mean score
went from 46 to 91.

Latency on an Apple-silicon laptop: rehearse p50 1.6 ms, p95 2.2 ms;
Fix all p50 32 ms, p95 48 ms.
