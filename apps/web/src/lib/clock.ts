import { create } from "zustand";
import type { Rehearsal } from "./types";

export const SPEEDS = [
  { label: "1 h = 4 s", minPerSec: 15 },
  { label: "1 h = 2 s", minPerSec: 30 },
  { label: "1 h = 1 s", minPerSec: 60 },
];

interface DayRange {
  day: number;
  t0: number;
  t1: number;
}

interface ClockState {
  t: number;
  playing: boolean;
  speed: number; // minutes of trip per real second
  days: DayRange[];
  redTimes: { t: number; id: string }[];
  pauseOnRed: boolean;
  selected: string | null;
  load: (r: Rehearsal, keepPosition?: boolean) => void;
  tick: (seconds: number) => void;
  seek: (t: number) => void;
  setPlaying: (p: boolean) => void;
  setSpeed: (s: number) => void;
  setPauseOnRed: (p: boolean) => void;
  select: (id: string | null) => void;
  dayAt: (t: number) => number;
}

export const useClock = create<ClockState>((set, get) => ({
  t: 0,
  playing: false,
  speed: 30,
  days: [],
  redTimes: [],
  pauseOnRed: true,
  selected: null,
  load: (r, keepPosition = false) => {
    const by = new Map<number, DayRange>();
    for (const e of r.timeline) {
      const d = by.get(e.day_index);
      if (!d) by.set(e.day_index, { day: e.day_index, t0: e.t0, t1: e.t1 });
      else {
        d.t0 = Math.min(d.t0, e.t0);
        d.t1 = Math.max(d.t1, e.t1);
      }
    }
    const days = [...by.values()].sort((a, b) => a.day - b.day);
    const redTimes = r.breakpoints.filter((b) => b.severity === "red").map((b) => ({ t: b.t, id: b.id }));
    if (keepPosition && days.length) {
      // A what-if swapped the rehearsal under the playhead: stay where you were.
      const { t, selected } = get();
      const lo = days[0].t0;
      const hi = days[days.length - 1].t1;
      set({ days, redTimes, t: Math.min(hi, Math.max(lo, t)), selected: r.breakpoints.some((b) => b.id === selected) ? selected : null });
      return;
    }
    set({
      days,
      t: days[0]?.t0 ?? 0,
      playing: false,
      selected: null,
      redTimes,
    });
  },
  dayAt: (t) => {
    const { days } = get();
    for (let i = days.length - 1; i >= 0; i--) if (t >= days[i].t0 - 1) return days[i].day;
    return days[0]?.day ?? 0;
  },
  tick: (seconds) => {
    const { t, speed, days, playing, pauseOnRed, redTimes } = get();
    if (!playing || !days.length) return;
    let next = t + seconds * speed;
    if (pauseOnRed) {
      const hit = redTimes.find((r) => r.t > t + 0.01 && r.t <= next);
      if (hit) {
        set({ t: hit.t, playing: false, selected: hit.id });
        return;
      }
    }
    const day = days.find((d) => t >= d.t0 - 1 && t <= d.t1 + 1) ?? days.find((d) => d.t0 > t);
    if (day && next > day.t1) {
      const after = days.find((d) => d.t0 > day.t1);
      if (after) next = after.t0;
      else {
        set({ t: day.t1, playing: false });
        return;
      }
    }
    set({ t: next });
  },
  seek: (t) => set({ t }),
  setPlaying: (playing) => {
    const { t, days } = get();
    const last = days[days.length - 1];
    if (playing && last && t >= last.t1) set({ t: days[0].t0 });
    set({ playing });
  },
  setSpeed: (speed) => set({ speed }),
  setPauseOnRed: (pauseOnRed) => set({ pauseOnRed }),
  select: (selected) => set({ selected }),
}));

export function prefersReducedMotion() {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}
