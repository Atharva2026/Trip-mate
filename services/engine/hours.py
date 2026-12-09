"""A small, strict parser for the common subset of OpenStreetMap opening_hours.

Supported: ``24/7``; weekday lists and ranges (``Mo-Fr``, ``Mo,We,Sa``);
several time spans (``06:00-12:30,17:00-20:00``); spans past midnight
(``18:00-02:00``); ``off`` / ``closed``; rules without days (every day).
Later rules override earlier ones for the days they name, as in OSM.

Anything outside this subset raises ``HoursParseError`` so the engine can mark
the stop "Unverified" instead of guessing.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_TIME = re.compile(r"^(\d{1,2}):(\d{2})$")


class HoursParseError(ValueError):
    pass


def _minutes(t: str) -> int:
    m = _TIME.match(t.strip())
    if not m:
        raise HoursParseError(f"bad time {t!r}")
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 24 or mi > 59:
        raise HoursParseError(f"bad time {t!r}")
    return h * 60 + mi


def _parse_days(sel: str) -> list[int]:
    out: list[int] = []
    for part in sel.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            if a not in DAYS or b not in DAYS:
                raise HoursParseError(f"bad day range {part!r}")
            i, j = DAYS.index(a), DAYS.index(b)
            k = i
            while True:
                out.append(k)
                if k == j:
                    break
                k = (k + 1) % 7
        else:
            if part not in DAYS:
                raise HoursParseError(f"bad day {part!r}")
            out.append(DAYS.index(part))
    return out


@dataclass
class OpeningHours:
    raw: str
    always: bool = False
    # weekday -> list of (start_min, end_min); end may exceed 1440 for spans past midnight
    week: dict[int, list[tuple[int, int]]] = field(default_factory=lambda: {i: [] for i in range(7)})

    @classmethod
    def parse(cls, raw: str) -> "OpeningHours":
        text = (raw or "").strip()
        if not text:
            raise HoursParseError("empty")
        oh = cls(raw=text)
        if text.replace(" ", "") == "24/7":
            oh.always = True
            return oh
        for rule in [r.strip() for r in text.split(";") if r.strip()]:
            if rule[:2] in ("PH", "SH"):
                continue  # public and school holidays are not simulated
            tokens = rule.split(None, 1)
            if tokens[0][:2] in DAYS and (len(tokens[0]) == 2 or tokens[0][2] in "-,"):
                days = _parse_days(tokens[0])
                rest = tokens[1].strip() if len(tokens) > 1 else ""
            else:
                days = list(range(7))
                rest = rule
            if rest.lower() in ("off", "closed"):
                for d in days:
                    oh.week[d] = []
                continue
            if not rest:
                raise HoursParseError(f"rule without times {rule!r}")
            spans: list[tuple[int, int]] = []
            for span in rest.split(","):
                if "-" not in span:
                    raise HoursParseError(f"bad span {span!r}")
                a, b = span.split("-", 1)
                s, e = _minutes(a), _minutes(b)
                if e <= s:
                    e += 1440
                spans.append((s, e))
            for d in days:
                oh.week[d] = sorted(spans)
        return oh

    def spans_on(self, date: dt.date) -> list[tuple[dt.datetime, dt.datetime]]:
        """Open intervals that start on ``date`` (local time)."""
        base = dt.datetime.combine(date, dt.time())
        if self.always:
            return [(base, base + dt.timedelta(days=1))]
        return [
            (base + dt.timedelta(minutes=s), base + dt.timedelta(minutes=e))
            for s, e in self.week[date.weekday()]
        ]

    def interval_at(self, t: dt.datetime) -> tuple[dt.datetime, dt.datetime] | None:
        if self.always:
            return (t - dt.timedelta(days=1), t + dt.timedelta(days=1))
        for date in (t.date() - dt.timedelta(days=1), t.date()):
            for s, e in self.spans_on(date):
                if s <= t < e:
                    return (s, e)
        return None

    def is_open(self, t: dt.datetime) -> bool:
        return self.interval_at(t) is not None

    def next_open(self, t: dt.datetime, within: dt.timedelta = dt.timedelta(days=1)) -> dt.datetime | None:
        if self.is_open(t):
            return t
        best = None
        for k in range(0, 8):
            for s, _ in self.spans_on(t.date() + dt.timedelta(days=k)):
                if s > t and (best is None or s < best):
                    best = s
            if best is not None:
                break
        if best is None or best - t > within:
            return None
        return best

    def closed_all_day(self, date: dt.date) -> bool:
        return not self.always and not self.week[date.weekday()]

    def describe_day(self, date: dt.date) -> str:
        if self.always:
            return "Open 24 hours"
        spans = self.week[date.weekday()]
        if not spans:
            return f"Closed on {DAY_NAMES[date.weekday()]}s"
        parts = [f"{fmt_clock_min(s)}–{fmt_clock_min(e)}" for s, e in spans]
        return f"{DAY_NAMES[date.weekday()]}: " + ", ".join(parts)


def try_parse(raw: str | None) -> OpeningHours | None:
    if not raw:
        return None
    try:
        return OpeningHours.parse(raw)
    except HoursParseError:
        return None


def fmt_clock_min(m: int) -> str:
    m %= 1440
    h, mi = divmod(m, 60)
    suffix = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}:{mi:02d} {suffix}" if mi else f"{h12} {suffix}"


def fmt_clock(t: dt.datetime) -> str:
    return fmt_clock_min(t.hour * 60 + t.minute)


def fmt_day_clock(t: dt.datetime) -> str:
    return f"{DAY_NAMES[t.weekday()]} {fmt_clock(t)}"
