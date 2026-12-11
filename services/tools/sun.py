"""Sunrise and sunset, computed locally (no API).

Thin wrapper over the engine's NOAA implementation so agents and the API can
share one source of truth with the sun-moment rule.
"""

from __future__ import annotations

import datetime as dt

from services.engine.hours import fmt_clock
from services.engine.sun import sun_times


def sun_summary(lat: float, lon: float, date: dt.date, tz_offset_min: int = 330) -> dict:
    t = sun_times(date, lat, lon, tz_offset_min)
    return {
        "date": date.isoformat(),
        "sunrise": fmt_clock(t["sunrise"]) if t["sunrise"] else None,
        "sunset": fmt_clock(t["sunset"]) if t["sunset"] else None,
        "dawn": fmt_clock(t["dawn"]) if t["dawn"] else None,
        "dusk": fmt_clock(t["dusk"]) if t["dusk"] else None,
        "source": "computed (NOAA solar equations)",
    }
