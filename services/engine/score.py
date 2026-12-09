"""Reality Score and data confidence."""

from __future__ import annotations

from .models import Breakpoint, Plan
from .rules import stop_verified

WEIGHTS = {"red": 25, "amber": 8, "tip": 2}


def reality_score(breakpoints: list[Breakpoint]) -> int:
    """S = max(0, 100 - 25R - 8A - 2T)."""
    penalty = sum(WEIGHTS[b.severity] for b in breakpoints)
    return max(0, 100 - penalty)


def counts(breakpoints: list[Breakpoint]) -> dict[str, int]:
    c = {"red": 0, "amber": 0, "tip": 0}
    for b in breakpoints:
        c[b.severity] += 1
    return c


def data_confidence(plan: Plan) -> float:
    """Share of stops with verified location, hours (where they matter) and price."""
    stops = [s for _, s in plan.all_stops()]
    if not stops:
        return 0.0
    return round(sum(1 for s in stops if stop_verified(s)) / len(stops), 3)
