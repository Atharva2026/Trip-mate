"""Command-line runner.

    tripmate rehearse data/samples/gokarna.json
    tripmate rehearse data/samples/gokarna.json --fix-all
    tripmate rehearse data/samples/gokarna.json --json
    tripmate benchmark [paths...] [--json out.json] [--no-tips]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .hours import fmt_clock
from .models import Plan, World
from .rehearse import rehearse

SEV = {"red": "\033[31m● RED  \033[0m", "amber": "\033[33m● AMBER\033[0m", "tip": "\033[90m● TIP  \033[0m"}


def load(path: str) -> tuple[Plan, World]:
    p = Path(path)
    if not p.exists() and not p.is_absolute():
        alt = Path(__file__).resolve().parents[2] / "data" / path
        if alt.exists():
            p = alt
    doc = json.loads(p.read_text())
    if "plan" in doc:
        return Plan.model_validate(doc["plan"]), World.model_validate(doc.get("world") or {})
    return Plan.model_validate(doc), World()


def print_result(plan: Plan, res) -> None:
    print(f"\n{plan.title}  ·  v{plan.version}  ·  Reality Score {res.score}  ·  data confidence {res.confidence:.0%}")
    print(f"red {res.counts['red']}  amber {res.counts['amber']}  tip {res.counts['tip']}  ·  rehearsed in {res.elapsed_ms:.0f} ms\n")
    by_stop: dict[str, list] = {}
    for b in res.breakpoints:
        by_stop.setdefault(b.stop_id or "", []).append(b)
    day = None
    for st in res.stops:
        if st.day_index != day:
            day = st.day_index
            d = plan.days[day]
            print(f"Day {day + 1} · {d.date:%a %d %b}")
        print(f"  {fmt_clock(st.start):>8} – {fmt_clock(st.end):<8} {st.name}")
        for b in by_stop.pop(st.stop_id, []):
            print(f"      {SEV[b.severity]} {b.title}: {b.message}")
    for bs in by_stop.values():
        for b in bs:
            print(f"  {SEV[b.severity]} {b.title}: {b.message}")
    print()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tripmate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rehearse", help="simulate a plan and list its breakpoints")
    r.add_argument("path")
    r.add_argument("--json", action="store_true", help="print the full RehearsalResult as JSON")
    r.add_argument("--fix-all", action="store_true", help="apply the best verified fix until no red breakpoints remain")
    b = sub.add_parser("benchmark", help="precision, recall, fix success and latency over labelled plans")
    b.add_argument("paths", nargs="*", help="case files or folders (default: data/samples and data/benchmark)")
    b.add_argument("--json", metavar="OUT", help="also write the report as JSON")
    b.add_argument("--no-tips", action="store_true", help="score red and amber breakpoints only")
    args = ap.parse_args(argv)

    if args.cmd == "benchmark":
        from services.worker import benchmark as bench

        rep = bench.run([Path(p) for p in args.paths] or None, include_tips=not args.no_tips)
        bench.print_report(rep)
        if args.json:
            Path(args.json).write_text(json.dumps(bench.to_dict(rep), indent=1))
        return 0

    plan, world = load(args.path)
    res = rehearse(plan, world)
    if args.json:
        print(res.model_dump_json(indent=1))
        return 0
    print_result(plan, res)
    if args.fix_all:
        from .repair import fix_all

        outcome = fix_all(plan, world)
        for step in outcome.applied:
            print(f"  ✓ {step.summary}  (score {step.score_before} → {step.score_after})")
        print_result(outcome.plan, outcome.result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
