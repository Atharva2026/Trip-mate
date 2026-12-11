"""Plan, world and rehearsal data models.

These are the shared schema of TripMate Rehearsal. The engine only reads a
``Plan`` and a ``World`` snapshot and returns a ``RehearsalResult``; it never
calls the network or an LLM.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from typing import Literal, Optional

from pydantic import BaseModel, Field

Mode = Literal["walk", "cab", "car", "bike", "bus", "train", "ferry", "flight"]
Severity = Literal["red", "amber", "tip"]
SunMoment = Literal["sunrise", "sunset"]
RoadType = Literal["city", "highway", "ghat", "hill", "village"]

# Categories whose opening hours matter. Beaches, viewpoints and walks are
# treated as always open unless a source says otherwise.
HOURS_MATTER = {"temple", "museum", "fort", "monument", "sight", "shop", "market", "activity", "cave", "park"}
MEAL_CATEGORIES = {"meal", "cafe", "restaurant"}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


class Evidence(BaseModel):
    """One computed or fetched fact, with where it came from."""

    kind: str  # opening_hours | route | sun | forecast | timetable | budget | curated | state | price
    label: str
    source: str
    fetched_at: Optional[str] = None
    url: Optional[str] = None


class StopFlags(BaseModel):
    outdoor: bool = False
    sun: Optional[SunMoment] = None
    booking_needed: bool = False
    meal: bool = False
    optional: bool = True  # may the repair loop drop it?


class Place(BaseModel):
    name: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    osm_id: Optional[str] = None
    opening_hours: Optional[str] = None  # OpenStreetMap opening_hours syntax
    entry_fee: Optional[float] = None
    road_type: Optional[RoadType] = None  # road type used to reach this place
    facts: list[Evidence] = Field(default_factory=list)
    resolved: bool = False  # coordinates found by the resolver or curated layer


class Stop(BaseModel):
    id: str
    name: str
    category: str = "sight"
    place: Place
    planned_start: Optional[str] = None  # "HH:MM"; a "not before" anchor
    duration_min: int = 60
    cost_pp: Optional[float] = None  # rupees per person; None = unknown
    flags: StopFlags = Field(default_factory=StopFlags)
    source_ref: Optional[str] = None  # sentence in the source text it came from


class Leg(BaseModel):
    mode: Mode = "cab"
    fixed_departure: Optional[str] = None  # "HH:MM" scheduled departure
    departures: list[str] = Field(default_factory=list)  # timetable for the day, "HH:MM"
    planned_minutes: Optional[int] = None  # what the plan claims the leg takes
    cost_pp: float = 0.0
    road_type: Optional[RoadType] = None
    service: Optional[str] = None  # e.g. "KSRTC 6:10 pm to Kumta"
    source_ref: Optional[str] = None


class Day(BaseModel):
    index: int
    date: dt.date
    wake_time: str = "07:00"
    stops: list[Stop] = Field(default_factory=list)
    legs: list[Leg] = Field(default_factory=list)  # legs[i] joins stops[i] -> stops[i+1]
    stay_cost_pp: float = 0.0
    note: Optional[str] = None

    def leg(self, i: int) -> Leg:
        if i < len(self.legs):
            return self.legs[i]
        return Leg()


class Traveller(BaseModel):
    id: str
    name: str
    budget_cap: Optional[float] = None
    must_dos: list[str] = Field(default_factory=list)
    vetoes: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    id: str = "plan"
    title: str = "Untitled trip"
    destination: str = ""
    origin: Optional[str] = None
    start_date: Optional[dt.date] = None
    tz_offset_min: int = 330  # India Standard Time
    party_size: int = 1
    budget_pp: Optional[float] = None
    travellers: list[Traveller] = Field(default_factory=list)
    days: list[Day] = Field(default_factory=list)
    version: int = 1
    source_type: str = "manual"  # vibe | text | pdf | sample | manual
    notes: list[str] = Field(default_factory=list)

    def all_stops(self) -> list[tuple[Day, Stop]]:
        return [(d, s) for d in self.days for s in d.stops]

    def find_stop(self, stop_id: str) -> Optional[tuple[Day, int]]:
        for d in self.days:
            for i, s in enumerate(d.stops):
                if s.id == stop_id:
                    return d, i
        return None

    def effective_travellers(self) -> list[Traveller]:
        if self.travellers:
            return self.travellers
        return [Traveller(id="group", name="Each person", budget_cap=self.budget_pp)]


# ---------------------------------------------------------------------------
# World snapshot: every external fact the engine may use
# ---------------------------------------------------------------------------


class RouteInfo(BaseModel):
    minutes: float
    km: float
    geometry: list[list[float]] = Field(default_factory=list)  # [[lon, lat], ...]
    source: str = "estimate"
    fetched_at: Optional[str] = None


class HourWeather(BaseModel):
    precip_prob: Optional[float] = None  # 0-100
    temp_c: Optional[float] = None


class WeatherSeries(BaseModel):
    lat: float
    lon: float
    source: str = "Open-Meteo"
    fetched_at: Optional[str] = None
    hours: dict[str, HourWeather] = Field(default_factory=dict)  # "YYYY-MM-DDTHH:00" local


class Alternative(BaseModel):
    """A nearby substitute a swap operator may use."""

    for_stop: str  # stop id
    name: str
    category: str
    lat: float
    lon: float
    opening_hours: Optional[str] = None
    entry_fee: Optional[float] = None
    source: str = "OpenStreetMap"


class LearnedFactor(BaseModel):
    """A road-time multiplier measured from real trips (Live mode check-ins)."""

    factor: float
    legs: int
    trips: int


class World(BaseModel):
    routes: dict[str, RouteInfo] = Field(default_factory=dict)  # key: route_key(a, b, mode)
    weather: list[WeatherSeries] = Field(default_factory=list)
    alternatives: list[Alternative] = Field(default_factory=list)
    road_factors: dict[str, float] = Field(default_factory=dict)  # road_type -> multiplier override
    learned: dict[str, LearnedFactor] = Field(default_factory=dict)  # bucket -> factor from real trips
    snapshot_at: Optional[str] = None


def route_key(a: Place, b: Place, mode: str) -> str:
    def p(x: Place) -> str:
        if x.lat is None or x.lon is None:
            return x.name.lower()
        return f"{x.lat:.4f},{x.lon:.4f}"

    group = "foot" if mode == "walk" else "road" if mode in ("cab", "car", "bike", "bus") else mode
    return f"{p(a)}>{p(b)}:{group}"


# ---------------------------------------------------------------------------
# Rehearsal output
# ---------------------------------------------------------------------------


class Meters(BaseModel):
    spend_pp: float = 0.0
    budget_pp: Optional[float] = None
    walk_km_today: float = 0.0
    awake_h: float = 0.0
    rain_risk_outdoor_h: float = 0.0


class TimelineEvent(BaseModel):
    kind: Literal["travel", "wait", "visit"]
    day_index: int
    stop_id: str
    stop_name: str
    start: dt.datetime
    end: dt.datetime
    t0: float  # minutes since trip start (playback clock)
    t1: float
    mode: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    meters: Meters = Field(default_factory=Meters)
    note: Optional[str] = None


class Breakpoint(BaseModel):
    id: str
    rule_id: str
    severity: Severity
    title: str
    message: str
    day_index: int
    stop_id: Optional[str] = None
    stop_name: Optional[str] = None
    traveller_id: Optional[str] = None
    sim_time: dt.datetime
    t: float
    lat: Optional[float] = None
    lon: Optional[float] = None
    evidence: list[Evidence] = Field(default_factory=list)

    @staticmethod
    def make_id(rule_id: str, day_index: int, anchor: str) -> str:
        raw = f"{rule_id}|{day_index}|{anchor}"
        return f"bp_{hashlib.sha1(raw.encode()).hexdigest()[:10]}"


class SunDay(BaseModel):
    day_index: int
    date: dt.date
    sunrise: Optional[dt.datetime]
    sunset: Optional[dt.datetime]
    dawn: Optional[dt.datetime]
    dusk: Optional[dt.datetime]


class PathSegment(BaseModel):
    """One travel leg as a timed polyline for the animated route."""

    mode: str
    day_index: int
    from_stop: str
    to_stop: str
    points: list[list[float]]  # [lon, lat, t] with t in minutes since trip start


class StopTiming(BaseModel):
    stop_id: str
    day_index: int
    name: str
    arrive: dt.datetime
    start: dt.datetime
    end: dt.datetime
    lat: Optional[float] = None
    lon: Optional[float] = None


class RehearsalResult(BaseModel):
    plan_id: str
    plan_version: int
    score: int
    confidence: float  # 0..1 share of stops with verified hours and prices
    counts: dict[str, int]
    breakpoints: list[Breakpoint]
    timeline: list[TimelineEvent]
    stops: list[StopTiming]
    path: list[PathSegment]  # drives the animated route
    sun: list[SunDay]
    trip_start: dt.datetime
    trip_end: dt.datetime
    spend_pp: dict[str, float]  # traveller id -> total
    elapsed_ms: float = 0.0

    def reds(self) -> list[Breakpoint]:
        return [b for b in self.breakpoints if b.severity == "red"]
