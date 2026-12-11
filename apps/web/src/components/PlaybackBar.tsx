import { Pause, Play, SkipBack } from "lucide-react";
import clsx from "clsx";
import { useEffect, useState } from "react";
import { SPEEDS, useClock } from "../lib/clock";
import type { Breakpoint, Rehearsal } from "../lib/types";
import {
  clockFromT,
  fmtClock,
  fmtDate,
  minutesOfDay,
  tFromClock,
} from "../lib/format";
import { skyGradient } from "../lib/sky";
import { SEVERITY } from "./Severity";

// "1 h = 4 s" reads as a ratio; on the button the seconds alone are enough.
const short = (label: string) => label.replace("1 h = ", "");

// Markers closer than this on screen share one diamond, so none hides another.
const MARKER_GAP_PX = 22;

/** Group problems whose markers would overlap at the track's current width. */
function clusterMarkers(bps: Breakpoint[], frac: (t: number) => number, widthPx: number) {
  const minGap = MARKER_GAP_PX / Math.max(1, widthPx);
  const sorted = [...bps].sort((a, b) => a.t - b.t);
  const groups: Breakpoint[][] = [];
  for (const b of sorted) {
    const last = groups[groups.length - 1];
    if (last && frac(b.t) - frac(last[0].t) < minGap) last.push(b);
    else groups.push([b]);
  }
  return groups;
}

/** Width of an element that may mount after the first render (a callback ref, not useRef). */
function useWidth<T extends HTMLElement>() {
  const [el, setEl] = useState<T | null>(null);
  const [width, setWidth] = useState(800);
  useEffect(() => {
    if (!el) return;
    setWidth(el.clientWidth);
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, [el]);
  return [setEl, width] as const;
}

export function PlaybackBar({ r }: { r: Rehearsal }) {
  const [trackRef, trackWidth] = useWidth<HTMLDivElement>();
  const {
    t,
    playing,
    speed,
    days,
    seek,
    setPlaying,
    setSpeed,
    pauseOnRed,
    setPauseOnRed,
    dayAt,
    select,
    selected,
  } = useClock();
  const day = dayAt(t);
  const range = days.find((d) => d.day === day) ?? days[0];
  if (!range) return null;
  const span = Math.max(1, range.t1 - range.t0);
  const bps = r.breakpoints.filter(
    (b) => b.day_index === day && b.severity !== "tip",
  );
  const sun = r.sun.find((s) => s.day_index === day);
  const m0 = minutesOfDay(clockFromT(r.trip_start, range.t0));
  const sky = skyGradient(
    m0,
    m0 + span,
    sun?.sunrise ? minutesOfDay(sun.sunrise) : 390,
    sun?.sunset ? minutesOfDay(sun.sunset) : 1080,
    24,
  );
  const frac = (tt: number) => Math.min(1, Math.max(0, (tt - range.t0) / span));
  const pct = (tt: number) => `${frac(tt) * 100}%`;
  const visits = r.stops.filter((s) => s.day_index === day);
  const now = clockFromT(r.trip_start, t);
  // Whole hours inside the day, every two or three hours so labels never crowd.
  const firstHour = Math.ceil(m0 / 60) * 60;
  const step = span > 14 * 60 ? 180 : 120;
  const ticks: number[] = [];
  for (let m = firstHour; m <= m0 + span; m += step) ticks.push(m);
  return (
    <div className="relative z-10 flex flex-col gap-3 border-t border-line bg-card/95 px-3 pb-4 pt-3 shadow-[0_-10px_30px_-24px_rgb(26_34_56/0.5)] backdrop-blur sm:px-5">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setPlaying(!playing)}
          className="btn btn-primary size-12 p-0"
          aria-label={playing ? "Pause" : "Play the rehearsal"}
        >
          {playing ? (
            <Pause className="size-5" fill="currentColor" />
          ) : (
            <Play className="size-5 translate-x-px" fill="currentColor" />
          )}
        </button>
        <button
          type="button"
          onClick={() => seek(range.t0)}
          className="btn btn-icon btn-ghost"
          aria-label="Back to the start of the day"
          title="Back to the start of the day"
        >
          <SkipBack className="size-4" />
        </button>
        <div
          className="seg max-w-full overflow-x-auto"
          role="tablist"
          aria-label="Days"
        >
          {days.map((d) => (
            <button
              key={d.day}
              role="tab"
              type="button"
              aria-selected={d.day === day}
              onClick={() => {
                seek(d.t0);
                select(null);
              }}
            >
              Day {d.day + 1}
              <span className="ml-1 hidden text-ink-3 md:inline">
                {r.sun[d.day] ? fmtDate(r.sun[d.day].date) : ""}
              </span>
            </button>
          ))}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2 text-sm text-ink-2">
          <label className="inline-flex cursor-pointer select-none items-center gap-2">
            <input
              type="checkbox"
              role="switch"
              checked={pauseOnRed}
              onChange={(e) => setPauseOnRed(e.target.checked)}
              className="peer sr-only"
            />
            <span
              aria-hidden
              className="relative h-5 w-9 rounded-full bg-paper-2 shadow-[inset_0_0_0_1px_var(--color-line)] transition-colors after:absolute after:left-0.5 after:top-0.5 after:size-4 after:rounded-full after:bg-white after:shadow after:transition-transform peer-checked:bg-route peer-checked:after:translate-x-4 peer-focus-visible:ring-2 peer-focus-visible:ring-route"
            />
            Stop at problems
          </label>
          <div className="seg" role="group" aria-label="Playback speed">
            {SPEEDS.map((s) => (
              <button
                key={s.minPerSec}
                type="button"
                aria-pressed={speed === s.minPerSec}
                aria-label={`Speed: ${s.label}`}
                title={s.label}
                onClick={() => setSpeed(s.minPerSec)}
                className="tabular-nums"
              >
                {short(s.label)}
                <span className="hidden text-ink-3 sm:inline"> / h</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      <div ref={trackRef} className="relative pt-7">
        {/* The current minute, riding the playhead */}
        <span
          aria-hidden
          className="pointer-events-none absolute top-0 z-20 -translate-x-1/2 rounded-full bg-ink px-2 py-0.5 text-xs font-semibold tabular-nums text-white shadow-[var(--shadow-soft)]"
          style={{
            left: `clamp(1.75rem, ${pct(t)}, calc(100% - 1.75rem))`,
          }}
        >
          {fmtClock(now)}
        </span>
        {clusterMarkers(bps, frac, trackWidth).map((group) => {
          const at = group.findIndex((b) => b.id === selected);
          const on = at >= 0;
          // Clicking a shared marker steps through its problems in time order.
          const next = group[(at + 1) % group.length];
          const worst = group.some((b) => b.severity === "red") ? "red" : "amber";
          const label = group
            .map((b) => `${SEVERITY[b.severity].label}: ${b.title}, ${fmtClock(b.sim_time)}`)
            .join("; ");
          return (
            <button
              key={group[0].id}
              type="button"
              aria-label={group.length > 1 ? `${group.length} problems. ${label}` : label}
              aria-pressed={on}
              onClick={() => {
                seek(next.t);
                select(next.id);
              }}
              className="group absolute top-3.5 z-10 grid size-6 -translate-x-1/2 place-items-center"
              style={{ left: `clamp(0.75rem, ${pct(group[0].t)}, calc(100% - 0.75rem))` }}
            >
              <span
                className={clsx(
                  "size-3 rotate-45 rounded-[2px] border-2 border-white shadow-[var(--shadow-soft)] transition-transform duration-200 group-hover:scale-125",
                  worst === "red" ? "bg-red" : "bg-amber",
                  on && "scale-150 ring-2 ring-ink/40",
                )}
              />
              {group.length > 1 && (
                <span
                  aria-hidden
                  className="absolute -right-1.5 -top-1.5 grid size-4 place-items-center rounded-full bg-ink text-[0.625rem] font-bold leading-none text-white ring-2 ring-card"
                >
                  {group.length}
                </span>
              )}
              <span
                role="tooltip"
                className={clsx(
                  "pointer-events-none absolute bottom-full mb-1.5 flex w-max max-w-60 flex-col gap-0.5 rounded-lg bg-ink px-2.5 py-1.5 text-left text-xs text-white opacity-0 shadow-[var(--shadow-pop)] transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100",
                  frac(group[0].t) < 0.2
                    ? "left-0"
                    : frac(group[0].t) > 0.8
                      ? "right-0"
                      : "left-1/2 -translate-x-1/2",
                )}
              >
                {group.map((b) => (
                  <span key={b.id} className={clsx(b.id === selected && "underline")}>
                    <span className="font-semibold">{b.title}</span>
                    <span className="ml-1.5 tabular-nums text-white/70">
                      {fmtClock(b.sim_time)}
                    </span>
                  </span>
                ))}
                {group.length > 1 && (
                  <span className="text-white/60">Click again for the next one</span>
                )}
              </span>
            </button>
          );
        })}
        <div
          className="relative h-10 overflow-hidden rounded-[var(--radius-tile)] shadow-[inset_0_0_0_1px_rgb(19_32_42/0.08)]"
          style={{ background: sky }}
        >
          {visits.map((v) => (
            <span
              key={v.stop_id}
              aria-hidden
              className="absolute top-1/2 h-2.5 -translate-y-1/2 rounded-full bg-white/90 shadow-[0_1px_2px_rgb(19_32_42/0.2)]"
              style={{
                left: pct(tFromClock(r.trip_start, v.start)),
                width: `calc(${pct(tFromClock(r.trip_start, v.end))} - ${pct(tFromClock(r.trip_start, v.start))})`,
              }}
            />
          ))}
          {bps.map((b) => (
            <span
              key={b.id}
              aria-hidden
              className={clsx(
                "absolute inset-y-0 w-px",
                b.severity === "red" ? "bg-red/60" : "bg-amber/60",
              )}
              style={{ left: pct(b.t) }}
            />
          ))}
          <span
            aria-hidden
            className="absolute inset-y-0 left-0 bg-ink/12"
            style={{ width: pct(t) }}
          />
        </div>
        <input
          type="range"
          min={range.t0}
          max={range.t1}
          step={1}
          value={Math.min(range.t1, Math.max(range.t0, t))}
          onChange={(e) => seek(Number(e.target.value))}
          className="sky-range absolute inset-x-0 bottom-0 h-10 w-full"
          aria-label="Time of day"
          aria-valuetext={fmtClock(now)}
        />
      </div>
      <div
        aria-hidden
        className="relative -mt-1.5 h-4 text-[0.6875rem] text-ink-3"
      >
        {ticks.map((m) => {
          const h = Math.floor(m / 60) % 24;
          const at = (m - m0) / span;
          return (
            <span
              key={m}
              className={clsx(
                "tabular absolute whitespace-nowrap",
                at < 0.04
                  ? ""
                  : at > 0.9
                    ? "-translate-x-full"
                    : "-translate-x-1/2",
              )}
              style={{ left: `${((m - m0) / span) * 100}%` }}
            >
              {h % 12 || 12} {h < 12 ? "am" : "pm"}
            </span>
          );
        })}
      </div>
    </div>
  );
}
