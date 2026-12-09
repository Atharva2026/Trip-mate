"""Sunrise, sunset and civil twilight computed locally (NOAA solar equations).

No API is needed; results are accurate to about a minute, which is far finer
than the sun-moment rule needs.
"""

from __future__ import annotations

import datetime as dt
import math

SUNRISE_ZENITH = 90.833  # includes refraction and the sun's radius
CIVIL_ZENITH = 96.0


def _julian_day(date: dt.date) -> float:
    return date.toordinal() + 1721424.5


def _event_utc_minutes(date: dt.date, lat: float, lon: float, zenith: float, rising: bool) -> float | None:
    """Minutes after UTC midnight of ``date`` when the sun crosses ``zenith``."""
    jd = _julian_day(date)
    t = (jd - 2451545.0) / 36525.0  # Julian centuries
    # Iterate twice for precision: evaluate solar terms at the event time.
    minutes = 720.0
    for _ in range(2):
        tt = t + (minutes / 1440.0) / 36525.0
        l0 = (280.46646 + tt * (36000.76983 + 0.0003032 * tt)) % 360
        m = 357.52911 + tt * (35999.05029 - 0.0001537 * tt)
        e = 0.016708634 - tt * (0.000042037 + 0.0000001267 * tt)
        mr = math.radians(m)
        c = (
            math.sin(mr) * (1.914602 - tt * (0.004817 + 0.000014 * tt))
            + math.sin(2 * mr) * (0.019993 - 0.000101 * tt)
            + math.sin(3 * mr) * 0.000289
        )
        true_long = l0 + c
        omega = 125.04 - 1934.136 * tt
        app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
        eps0 = 23 + (26 + (21.448 - tt * (46.815 + tt * (0.00059 - tt * 0.001813))) / 60) / 60
        eps = eps0 + 0.00256 * math.cos(math.radians(omega))
        decl = math.degrees(math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(app_long))))
        y = math.tan(math.radians(eps / 2)) ** 2
        l0r = math.radians(l0)
        eq_time = 4 * math.degrees(
            y * math.sin(2 * l0r)
            - 2 * e * math.sin(mr)
            + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
            - 0.5 * y * y * math.sin(4 * l0r)
            - 1.25 * e * e * math.sin(2 * mr)
        )
        latr = math.radians(lat)
        declr = math.radians(decl)
        cos_ha = (math.cos(math.radians(zenith)) / (math.cos(latr) * math.cos(declr))) - math.tan(latr) * math.tan(declr)
        if cos_ha < -1 or cos_ha > 1:
            return None  # polar day or night
        ha = math.degrees(math.acos(cos_ha))
        if rising:
            ha = -ha
        minutes = 720 - 4 * (lon - ha) - eq_time
    return minutes


def sun_event(date: dt.date, lat: float, lon: float, tz_offset_min: int, kind: str) -> dt.datetime | None:
    """Local (naive) time of ``kind`` in sunrise | sunset | dawn | dusk."""
    zenith = SUNRISE_ZENITH if kind in ("sunrise", "sunset") else CIVIL_ZENITH
    rising = kind in ("sunrise", "dawn")
    m = _event_utc_minutes(date, lat, lon, zenith, rising)
    if m is None:
        return None
    local = dt.datetime.combine(date, dt.time()) + dt.timedelta(minutes=m + tz_offset_min)
    return local.replace(second=0, microsecond=0)


def sun_times(date: dt.date, lat: float, lon: float, tz_offset_min: int = 330) -> dict[str, dt.datetime | None]:
    return {k: sun_event(date, lat, lon, tz_offset_min, k) for k in ("dawn", "sunrise", "sunset", "dusk")}
