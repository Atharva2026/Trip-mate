"""Lookups into the curated layer (data/curated/destinations.json)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from services.engine.models import Evidence, Place

CURATED_PATH = Path(__file__).resolve().parents[2] / "data" / "curated" / "destinations.json"
SOURCE = "TripMate curated layer (verify)"


@lru_cache(maxsize=1)
def load() -> dict:
    with open(CURATED_PATH, encoding="utf-8") as f:
        return json.load(f)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def find_destination(text: str) -> dict | None:
    t = f" {_norm(text)} "
    best = None
    for d in load()["destinations"]:
        for alias in [d["name"], *d.get("aliases", [])]:
            a = _norm(alias)
            if a and f" {a} " in t and (best is None or len(a) > best[1]):
                best = (d, len(a))
    return best[0] if best else None


def destination_by_id(dest_id: str) -> dict | None:
    for d in load()["destinations"]:
        if d["id"] == dest_id:
            return d
    return None


def match_place(name: str, destination: dict | None) -> dict | None:
    """Best curated place whose name or alias appears in ``name``."""
    if not destination:
        return None
    t = f" {_norm(name)} "
    best = None
    for p in destination.get("places", []):
        for alias in [p["name"], *p.get("aliases", [])]:
            a = _norm(alias)
            if a and f" {a} " in t and (best is None or len(a) > best[1]):
                best = (p, len(a))
    return best[0] if best else None


def place_from_curated(p: dict, fetched_at: str | None = None) -> Place:
    facts = [Evidence(kind="location", label=f"{p['name']} ({p['lat']:.4f}, {p['lon']:.4f}), approximate", source=SOURCE, fetched_at=fetched_at)]
    if p.get("opening_hours"):
        facts.append(Evidence(kind="opening_hours", label=p["opening_hours"], source=SOURCE, fetched_at=fetched_at))
    if p.get("entry_fee") is not None:
        facts.append(Evidence(kind="price", label=f"Entry ₹{p['entry_fee']}", source=SOURCE, fetched_at=fetched_at))
    if p.get("booking"):
        facts.append(Evidence(kind="booking", label=p["booking"], source=SOURCE, fetched_at=fetched_at))
    return Place(
        name=p["name"],
        lat=p["lat"],
        lon=p["lon"],
        opening_hours=p.get("opening_hours"),
        entry_fee=p.get("entry_fee"),
        road_type=p.get("road_type"),
        facts=facts,
        resolved=True,
    )
