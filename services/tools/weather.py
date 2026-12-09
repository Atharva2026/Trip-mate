"""Hourly weather from Open-Meteo (free for non-commercial use, CC BY 4.0).

One call per trip location covers every day of the trip; dates beyond the
16-day forecast window simply return no hours, and the weather rules stay
silent rather than guess.
"""

from __future__ import annotations

import datetime as dt
import logging

import requests

from services.core.http import USER_AGENT
from services.engine.models import HourWeather, WeatherSeries, now_iso

logger = logging.getLogger("tripmate.weather")

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0)"


def hourly_forecast(lat: float, lon: float, start: dt.date, end: dt.date, tz: str = "Asia/Kolkata") -> WeatherSeries:
    today = dt.date.today()
    horizon = today + dt.timedelta(days=15)
    series = WeatherSeries(lat=round(lat, 4), lon=round(lon, 4), source="Open-Meteo", fetched_at=now_iso())
    s, e = max(start, today), min(end, horizon)
    if s > e:
        return series  # outside the forecast window
    res = requests.get(
        FORECAST_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "hourly": "precipitation_probability,temperature_2m",
            "timezone": tz,
            "start_date": s.isoformat(),
            "end_date": e.isoformat(),
        },
        headers={"User-Agent": USER_AGENT},
        timeout=8,
    )
    res.raise_for_status()
    h = res.json().get("hourly", {})
    for t, p, temp in zip(h.get("time", []), h.get("precipitation_probability", []), h.get("temperature_2m", [])):
        series.hours[t[:13] + ":00"] = HourWeather(precip_prob=p, temp_c=temp)
    return series


def elevation(lat: float, lon: float) -> float | None:
    res = requests.get(ELEVATION_URL, params={"latitude": lat, "longitude": lon}, headers={"User-Agent": USER_AGENT}, timeout=6)
    res.raise_for_status()
    vals = res.json().get("elevation") or []
    return vals[0] if vals else None
