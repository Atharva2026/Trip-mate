"""Where world snapshots get factors learned from real trips.

The API registers a source backed by its store; without one (CLI, tests of the
engine) nothing is learned and rehearsals use the built-in road factors.
"""

from __future__ import annotations

from typing import Callable

from services.engine.models import LearnedFactor

_source: Callable[[], dict[str, LearnedFactor]] = dict


def set_source(fn: Callable[[], dict[str, LearnedFactor]]) -> None:
    global _source
    _source = fn


def current() -> dict[str, LearnedFactor]:
    try:
        return _source()
    except Exception:  # noqa: BLE001  never let learning break a rehearsal
        return {}


def stamp() -> tuple:
    """Changes whenever the learned factors do; for cache keys."""
    return tuple(sorted((k, v.factor) for k, v in current().items()))
