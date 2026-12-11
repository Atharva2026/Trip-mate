"""Benchmark harness: how well the engine finds what a careful human would flag.

Each case is a JSON file with ``plan``, ``world`` (a frozen snapshot, so runs are
offline and repeatable) and ``labels``: the breakpoints a reviewer expects, as
``{"rule_id", "stop_id" | null, "day_index"?, "why"}``.

A prediction matches a label when the rule is the same and it points at the same
stop (or, for day-level labels, the same day). Each label matches at most once.

    tripmate benchmark                       # data/samples + data/benchmark
    tripmate benchmark path/to/cases --json out.json

Reports per-rule precision and recall, how often Fix all clears every red, and
rehearsal and repair latency.
"""

from __future__ import annotations

import json
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from services.engine.models import Breakpoint, Plan, World
from services.engine.rehearse import rehearse
from services.engine.repair import fix_all

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DIRS = [ROOT / "data" / "samples", ROOT / "data" / "benchmark"]


@dataclass
class Case:
    name: str
    plan: Plan
    world: World
    labels: list[dict]


@dataclass
class Tally:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float | None:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None


@dataclass
class Report:
    cases: int = 0
    labels: int = 0
    by_rule: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    misses: list[str] = field(default_factory=list)
    extras: list[str] = field(default_factory=list)
    rehearse_ms: list[float] = field(default_factory=list)
    fix_ms: list[float] = field(default_factory=list)
    fixed: int = 0
    needed_fix: int = 0
    score_before: list[int] = field(default_factory=list)
    score_after: list[int] = field(default_factory=list)


def load_cases(paths: list[Path]) -> list[Case]:
    files: list[Path] = []
    for p in paths:
        files += sorted(p.glob("*.json")) if p.is_dir() else [p] if p.exists() else []
    cases = []
    for f in files:
        doc = json.loads(f.read_text())
        if "labels" not in doc or "plan" not in doc:
            continue
        cases.append(Case(f.stem, Plan.model_validate(doc["plan"]), World.model_validate(doc.get("world") or {}), doc["labels"]))
    return cases


def _matches(label: dict, bp: Breakpoint) -> bool:
    if label["rule_id"] != bp.rule_id:
        return False
    if label.get("stop_id"):
        return bp.stop_id == label["stop_id"]
    return label.get("day_index") is None or bp.day_index == label["day_index"]


def score_case(case: Case, bps: list[Breakpoint], rep: Report, include_tips: bool) -> None:
    preds = [b for b in bps if include_tips or b.severity != "tip"]
    labels = [lb for lb in case.labels if include_tips or lb["rule_id"] not in _TIP_RULES]
    used: set[int] = set()
    for lb in labels:
        hit = next((i for i, b in enumerate(preds) if i not in used and _matches(lb, b)), None)
        if hit is None:
            rep.by_rule[lb["rule_id"]].fn += 1
            rep.misses.append(f"{case.name}: missed {lb['rule_id']} at {lb.get('stop_id') or 'day ' + str(lb.get('day_index', 0) + 1)} ({lb.get('why', '')})")
        else:
            used.add(hit)
            rep.by_rule[lb["rule_id"]].tp += 1
    for i, b in enumerate(preds):
        if i not in used:
            rep.by_rule[b.rule_id].fp += 1
            rep.extras.append(f"{case.name}: unlabelled {b.severity} {b.rule_id} at {b.stop_name or 'day ' + str(b.day_index + 1)}: {b.message}")
    rep.labels += len(labels)


_TIP_RULES = {"booking_needed", "backtracking"}


def run(paths: list[Path] | None = None, repeats: int = 5, include_tips: bool = True) -> Report:
    rep = Report()
    for case in load_cases(paths or DEFAULT_DIRS):
        rep.cases += 1
        res = None
        for _ in range(repeats):
            t0 = time.perf_counter()
            res = rehearse(case.plan, case.world)
            rep.rehearse_ms.append((time.perf_counter() - t0) * 1000)
        assert res is not None
        score_case(case, res.breakpoints, rep, include_tips)
        rep.score_before.append(res.score)
        if res.counts["red"]:
            rep.needed_fix += 1
            t0 = time.perf_counter()
            out = fix_all(case.plan, case.world)
            rep.fix_ms.append((time.perf_counter() - t0) * 1000)
            rep.score_after.append(out.result.score)
            if not out.result.counts["red"]:
                rep.fixed += 1
        else:
            rep.score_after.append(res.score)
    return rep


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _p(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def to_dict(rep: Report) -> dict:
    total = Tally(sum(t.tp for t in rep.by_rule.values()), sum(t.fp for t in rep.by_rule.values()), sum(t.fn for t in rep.by_rule.values()))
    return {
        "cases": rep.cases,
        "labels": rep.labels,
        "micro": {"precision": total.precision, "recall": total.recall, "tp": total.tp, "fp": total.fp, "fn": total.fn},
        "by_rule": {k: {"precision": t.precision, "recall": t.recall, "tp": t.tp, "fp": t.fp, "fn": t.fn} for k, t in sorted(rep.by_rule.items())},
        "fix_all": {"needed": rep.needed_fix, "cleared_all_reds": rep.fixed,
                    "mean_score_before": statistics.fmean(rep.score_before) if rep.score_before else None,
                    "mean_score_after": statistics.fmean(rep.score_after) if rep.score_after else None},
        "latency_ms": {"rehearse_p50": _p(rep.rehearse_ms, 0.5), "rehearse_p95": _p(rep.rehearse_ms, 0.95),
                       "fix_all_p50": _p(rep.fix_ms, 0.5), "fix_all_p95": _p(rep.fix_ms, 0.95)},
        "misses": rep.misses,
        "unlabelled": rep.extras,
    }


def print_report(rep: Report) -> None:
    d = to_dict(rep)
    m = d["micro"]
    print(f"\n{d['cases']} plans, {d['labels']} labelled breakpoints")
    print(f"Overall: precision {_pct(m['precision'])}, recall {_pct(m['recall'])}  (tp {m['tp']}, fp {m['fp']}, fn {m['fn']})\n")
    print(f"  {'rule':<22}{'precision':>10}{'recall':>8}{'tp':>5}{'fp':>5}{'fn':>5}")
    for k, t in d["by_rule"].items():
        print(f"  {k:<22}{_pct(t['precision']):>10}{_pct(t['recall']):>8}{t['tp']:>5}{t['fp']:>5}{t['fn']:>5}")
    f = d["fix_all"]
    print(f"\nFix all cleared every red in {f['cleared_all_reds']} of {f['needed']} plans that had one; "
          f"mean score {f['mean_score_before']:.0f} before, {f['mean_score_after']:.0f} after.")
    lat = d["latency_ms"]
    print(f"Latency: rehearse p50 {lat['rehearse_p50']:.1f} ms, p95 {lat['rehearse_p95']:.1f} ms; "
          f"fix all p50 {lat['fix_all_p50']:.0f} ms, p95 {lat['fix_all_p95']:.0f} ms.")
    if d["misses"]:
        print("\nMissed:")
        for s in d["misses"]:
            print("  " + s)
    if d["unlabelled"]:
        print("\nFlagged but not labelled (false positives, or labels to add):")
        for s in d["unlabelled"]:
            print("  " + s)
    print()
