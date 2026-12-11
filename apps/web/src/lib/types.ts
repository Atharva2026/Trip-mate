export type Severity = "red" | "amber" | "tip";

export interface Evidence {
  kind: string;
  label: string;
  source: string;
  fetched_at?: string | null;
  url?: string | null;
}

export interface Place {
  name: string;
  lat: number | null;
  lon: number | null;
  opening_hours: string | null;
  entry_fee: number | null;
  road_type: string | null;
  facts: Evidence[];
  resolved: boolean;
}

export interface Stop {
  id: string;
  name: string;
  category: string;
  place: Place;
  planned_start: string | null;
  duration_min: number;
  cost_pp: number | null;
  flags: {
    outdoor: boolean;
    sun: "sunrise" | "sunset" | null;
    booking_needed: boolean;
    meal: boolean;
    optional: boolean;
  };
  source_ref: string | null;
}

export interface Leg {
  mode: string;
  fixed_departure: string | null;
  planned_minutes: number | null;
  cost_pp: number;
  road_type: string | null;
  source_ref: string | null;
}

export interface Day {
  index: number;
  date: string;
  wake_time: string;
  stops: Stop[];
  legs: Leg[];
  stay_cost_pp: number;
  note: string | null;
}

export interface PlanDoc {
  id: string;
  title: string;
  destination: string;
  origin: string | null;
  start_date: string | null;
  tz_offset_min?: number;
  party_size: number;
  budget_pp: number | null;
  days: Day[];
  version: number;
  source_type: string;
  notes: string[];
}

export interface PlanRow {
  id: string;
  title: string;
  destination: string | null;
  status: "parsing" | "ready" | "error";
  error: string | null;
  version: number;
  source_type: string;
  source_text: string | null;
  doc: PlanDoc | null;
  summary: string | null;
  parser: string | null;
  rehearsal_id: string | null;
  score: number | null;
  created_at: string;
  updated_at: string;
}

export interface Meters {
  spend_pp: number;
  budget_pp: number | null;
  walk_km_today: number;
  awake_h: number;
  rain_risk_outdoor_h: number;
}

export interface TimelineEvent {
  kind: "travel" | "wait" | "visit";
  day_index: number;
  stop_id: string;
  stop_name: string;
  start: string;
  end: string;
  t0: number;
  t1: number;
  mode: string | null;
  lat: number | null;
  lon: number | null;
  meters: Meters;
  note: string | null;
}

export interface Breakpoint {
  id: string;
  rule_id: string;
  severity: Severity;
  title: string;
  message: string;
  day_index: number;
  stop_id: string | null;
  stop_name: string | null;
  sim_time: string;
  t: number;
  lat: number | null;
  lon: number | null;
  evidence: Evidence[];
}

export interface StopTiming {
  stop_id: string;
  day_index: number;
  name: string;
  arrive: string;
  start: string;
  end: string;
  lat: number | null;
  lon: number | null;
}

export interface PathSegment {
  mode: string;
  day_index: number;
  from_stop: string;
  to_stop: string;
  points: [number, number, number][];
}

export interface SunDay {
  day_index: number;
  date: string;
  sunrise: string | null;
  sunset: string | null;
  dawn: string | null;
  dusk: string | null;
}

export interface Rehearsal {
  id: string;
  plan_id: string;
  plan_version: number;
  current_version?: number;
  summary?: string | null;
  score: number;
  confidence: number;
  counts: Record<Severity, number>;
  breakpoints: Breakpoint[];
  timeline: TimelineEvent[];
  stops: StopTiming[];
  path: PathSegment[];
  sun: SunDay[];
  trip_start: string;
  trip_end: string;
  spend_pp: Record<string, number>;
  elapsed_ms: number;
}

export interface DiffRow {
  stop_id: string;
  name: string;
  start: string;
  end: string;
  status: "same" | "removed" | "added" | "moved" | "retimed";
}

export interface DayDiff {
  day_index: number;
  date: string;
  before: DiffRow[];
  after: DiffRow[];
}

export interface Fix {
  id: string;
  operator: string;
  summary: string;
  breakpoint_id: string;
  score_before: number;
  score_after: number;
  score_gain: number;
  change_size: number;
  diff: DayDiff[];
}

export interface FixAll {
  id: string;
  score_before: number;
  score_after: number;
  steps: {
    summary: string;
    operator: string;
    score_before: number;
    score_after: number;
  }[];
  diff: DayDiff[];
  after_counts: Record<Severity, number>;
}

export interface Sample {
  id: string;
  title: string;
  destination: string;
  origin: string | null;
  days: number;
  party_size: number;
  budget_pp: number | null;
  score: number;
  counts: Record<Severity, number>;
  text: string | null;
  photo: { image: string; thumb: string; page: string; of: string } | null;
}

export interface Badge {
  overall: "fits" | "tight" | "clash";
  budget: "fits" | "tight" | "over" | "unknown";
  must_dos: { text: string; met: boolean }[];
  vetoes: { text: string; conflict: boolean }[];
}

export interface StepEvent {
  type: "hello" | "step" | "resolve" | "route" | "weather" | "done" | "error";
  step?: string;
  label?: string;
  status?: "start" | "done";
  detail?: string | null;
  message?: string | null;
  name?: string;
  steps?: [string, string][];
  rehearsal_id?: string;
  score?: number;
}

export interface PlaceMedia {
  image: string;
  thumb: string;
  file: string;
  image_page: string;
  source: string;
  title?: string;
  description?: string | null;
  wikipedia?: string | null;
}

export interface NearbyPlace {
  id: string;
  name: string;
  description: string | null;
  label: string;
  category: string;
  lat: number;
  lon: number;
  image: string | null;
  thumb: string | null;
  image_page: string | null;
  wikipedia: string | null;
  opening_hours: string | null;
  entry_fee: number | null;
  osm_id: string | null;
  duration_min: number;
  fame: number;
  near: { day_index: number; stop_id: string; stop_name: string; km: number };
}

export interface PlacesResponse {
  status: "ready" | "pending" | "refreshing" | "off";
  stops: Record<string, PlaceMedia>;
  places: NearbyPlace[];
  credit?: string;
}

export interface LeaveBy {
  leave_by: string;
  slack_min: number;
  because: { title: string; stop_name: string | null; reason: string };
  from?: string | null; // live mode: the stop you're standing at
  spare_min?: number; // live mode: minutes from check-in to leave-by
}

export interface ChecklistItem {
  id: string;
  group: "book" | "pack" | "day";
  text: string;
  detail: string | null;
  day_index: number | null;
}

export interface RainPlan {
  day_index: number;
  stop_id: string;
  stop_name: string;
  forecast: string | null;
  alt: {
    name: string;
    category: string;
    label?: string | null;
    description?: string | null;
    image?: string | null;
    thumb?: string | null;
    image_page?: string | null;
    wikipedia?: string | null;
    km: number;
  };
  score_before: number;
  score_after: number;
  new_problems: { title: string; severity: "red" | "amber"; message: string }[];
  doc: PlanDoc;
}

export interface DaySwap {
  kind: "move" | "trade" | "days";
  title: string;
  why: string | null;
  wet_before_h: number;
  wet_after_h: number;
  score_before: number;
  score_after: number;
  new_problems: { title: string; severity: Severity; message: string }[];
  doc: PlanDoc;
}

export interface CompareSide {
  id: string;
  title: string;
  destination: string;
  score: number;
  confidence: number;
  red: number;
  amber: number;
  problems: {
    severity: Severity;
    title: string;
    message: string;
    day_index: number;
    stop_name: string | null;
    rule_id: string;
  }[];
  days: {
    index: number;
    date: string;
    stops: string[];
    starts: string | null;
    ends: string | null;
    awake_h: number;
    walk_km: number;
    red: number;
    amber: number;
  }[];
  places: string[];
}

export type Comparison =
  | { ready: false; status: Record<string, string> }
  | {
      ready: true;
      a: CompareSide;
      b: CompareSide;
      shared: string[];
      only_a: string[];
      only_b: string[];
      verdict: string[];
    };

export interface LearnedFactor {
  factor: number;
  legs: number;
  trips: number;
}

export interface TripReview {
  checkins: number;
  stops: {
    stop_id: string;
    name: string;
    day_index: number;
    planned: string | null;
    rehearsed: string;
    actual: string;
    vs_plan_min: number | null;
    vs_rehearsal_min: number;
  }[];
  legs: {
    from: string;
    to: string;
    day_index: number;
    mode: string;
    bucket: string;
    actual_min: number;
    rehearsed_min: number;
    factor: number;
  }[];
  shared: number;
  learned: Record<string, LearnedFactor>;
}
