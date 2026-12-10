import { Pause, Play, SkipBack } from "lucide-react";
import clsx from "clsx";
import { SPEEDS, useClock } from "../lib/clock";
import type { Rehearsal } from "../lib/types";
import { clockFromT, fmtClock, fmtDate, minutesOfDay, tFromClock } from "../lib/format";
import { skyGradient } from "../lib/sky";
import { SEVERITY } from "./Severity";

export function PlaybackBar({ r }: { r: Rehearsal }) {
  const { t, playing, speed, days, seek, setPlaying, setSpeed, pauseOnRed, setPauseOnRed, dayAt, select } = useClock();
  const day = dayAt(t);
  const range = days.find((d) => d.day === day) ?? days[0];
  if (!range) return null;
  const span = Math.max(1, range.t1 - range.t0);
  const bps = r.breakpoints.filter((b) => b.day_index === day && b.severity !== "tip");
  const sun = r.sun.find((s) => s.day_index === day);
  const m0 = minutesOfDay(clockFromT(r.trip_start, range.t0));
  const sky = skyGradient(m0, m0 + span, sun?.sunrise ? minutesOfDay(sun.sunrise) : 390, sun?.sunset ? minutesOfDay(sun.sunset) : 1080, 24);
  const pct = (tt: number) => `${Math.min(100, Math.max(0, ((tt - range.t0) / span) * 100))}%`;
  const visits = r.stops.filter((s) => s.day_index === day);
  return (
    <div className="flex flex-col gap-2.5 border-t border-line bg-card/95 px-4 pb-4 pt-3 backdrop-blur sm:px-6">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setPlaying(!playing)}
          className="inline-flex size-10 items-center justify-center rounded-full bg-ink text-white hover:bg-ink-2"
          aria-label={playing ? "Pause" : "Play the rehearsal"}
        >
          {playing ? <Pause className="size-5" fill="currentColor" /> : <Play className="size-5 translate-x-px" fill="currentColor" />}
        </button>
        <button type="button" onClick={() => seek(range.t0)} className="inline-flex size-9 items-center justify-center rounded-full text-ink-2 hover:bg-paper-2" aria-label="Back to the start of the day">
          <SkipBack className="size-4" />
        </button>
        <div className="ml-1 flex gap-1" role="tablist" aria-label="Days">
          {days.map((d) => (
            <button
              key={d.day}
              role="tab"
              aria-selected={d.day === day}
              onClick={() => {
                seek(d.t0);
                select(null);
              }}
              className={clsx("rounded-full px-3 py-1.5 text-sm transition-colors", d.day === day ? "bg-ink text-white" : "text-ink-2 hover:bg-paper-2")}
            >
              Day {d.day + 1}
              <span className="ml-1 hidden opacity-75 md:inline">{r.sun[d.day] ? fmtDate(r.sun[d.day].date) : ""}</span>
            </button>
          ))}
        </div>
        <div className="ml-auto flex items-center gap-3 text-sm text-ink-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5">
            <input type="checkbox" checked={pauseOnRed} onChange={(e) => setPauseOnRed(e.target.checked)} className="accent-route" />
            Stop at problems
          </label>
          <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="rounded-md border border-line bg-card px-2 py-1" aria-label="Playback speed">
            {SPEEDS.map((s) => (
              <option key={s.minPerSec} value={s.minPerSec}>
                {s.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="relative pt-3">
        {bps.map((b) => (
          <button
            key={b.id}
            type="button"
            title={`${b.title}, ${fmtClock(b.sim_time)}`}
            aria-label={`${SEVERITY[b.severity].label}: ${b.title}, ${fmtClock(b.sim_time)}`}
            onClick={() => {
              seek(b.t);
              select(b.id);
            }}
            className={clsx(
              "absolute top-0 z-10 size-3 -translate-x-1/2 rotate-45 rounded-[2px] border-2 border-white shadow-sm transition-transform hover:scale-125",
              b.severity === "red" ? "bg-red" : "bg-amber",
            )}
            style={{ left: pct(b.t) }}
          />
        ))}
        <div className="relative h-9 overflow-hidden rounded-lg shadow-[inset_0_0_0_1px_rgb(19_32_42/0.08)]" style={{ background: sky }}>
          {visits.map((v) => (
            <span
              key={v.stop_id}
              aria-hidden
              className="absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-white/85"
              style={{ left: pct(tFromClock(r.trip_start, v.start)), width: `calc(${pct(tFromClock(r.trip_start, v.end))} - ${pct(tFromClock(r.trip_start, v.start))})` }}
            />
          ))}
          <span aria-hidden className="absolute inset-y-0 left-0 bg-ink/10" style={{ width: pct(t) }} />
        </div>
        <input
          type="range"
          min={range.t0}
          max={range.t1}
          step={1}
          value={Math.min(range.t1, Math.max(range.t0, t))}
          onChange={(e) => seek(Number(e.target.value))}
          className="sky-range absolute inset-x-0 bottom-0 h-9 w-full"
          aria-label="Time of day"
          aria-valuetext={fmtClock(clockFromT(r.trip_start, t))}
        />
      </div>
    </div>
  );
}
