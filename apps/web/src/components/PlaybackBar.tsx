import { Pause, Play, SkipBack } from "lucide-react";
import clsx from "clsx";
import { SPEEDS, useClock } from "../lib/clock";
import type { Rehearsal } from "../lib/types";
import { fmtDate } from "../lib/format";
import { SEVERITY } from "./Severity";

export function PlaybackBar({ r }: { r: Rehearsal }) {
  const { t, playing, speed, days, seek, setPlaying, setSpeed, pauseOnRed, setPauseOnRed, dayAt, select } = useClock();
  const day = dayAt(t);
  const range = days.find((d) => d.day === day) ?? days[0];
  if (!range) return null;
  const span = Math.max(1, range.t1 - range.t0);
  const bps = r.breakpoints.filter((b) => b.day_index === day && b.severity !== "tip");
  return (
    <div className="flex flex-col gap-3 border-t border-line bg-white/95 px-4 py-3 backdrop-blur sm:px-6">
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
              className={clsx("rounded-full px-3 py-1.5 text-sm", d.day === day ? "bg-route text-white" : "text-ink-2 hover:bg-paper-2")}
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
          <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="rounded-md border border-line bg-white px-2 py-1" aria-label="Playback speed">
            {SPEEDS.map((s) => (
              <option key={s.minPerSec} value={s.minPerSec}>
                {s.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="relative h-6">
        <input
          type="range"
          min={range.t0}
          max={range.t1}
          step={1}
          value={Math.min(range.t1, Math.max(range.t0, t))}
          onChange={(e) => seek(Number(e.target.value))}
          className="absolute inset-0 w-full accent-route"
          aria-label="Time of day"
        />
        {bps.map((b) => (
          <button
            key={b.id}
            type="button"
            title={b.title}
            aria-label={`${SEVERITY[b.severity].label}: ${b.title}`}
            onClick={() => {
              seek(b.t);
              select(b.id);
            }}
            className={clsx("absolute -top-2 size-3 -translate-x-1/2 rotate-45 border border-white", b.severity === "red" ? "bg-red" : "bg-amber")}
            style={{ left: `${((b.t - range.t0) / span) * 100}%` }}
          />
        ))}
      </div>
    </div>
  );
}
