import clsx from "clsx";
import { Loader2, Minus, Plus, RotateCcw } from "lucide-react";
import type { WhatIfChanges } from "../lib/api";
import type { PlanDoc, Rehearsal, Severity } from "../lib/types";
import { fmtClock, fmtDate } from "../lib/format";
import { SeverityMark } from "./Severity";
import { scoreTone } from "./ScoreBreakdown";

export const NO_CHANGES: WhatIfChanges = { skip: [], shift: {}, extend: {} };

export const hasChanges = (w: WhatIfChanges) =>
  w.skip.length > 0 ||
  Object.values(w.shift).some(Boolean) ||
  Object.values(w.extend).some(Boolean);

const SHIFTS = [
  { v: -60, label: "1 h earlier" },
  { v: -30, label: "30 min earlier" },
  { v: 0, label: "As planned" },
  { v: 30, label: "30 min later" },
];
const RANK: Record<Severity, number> = { red: 0, amber: 1, tip: 2 };

export function WhatIfPanel({
  doc,
  day,
  base,
  shown,
  w,
  onChange,
  pending,
  editable,
  onSave,
  saving,
}: {
  doc: PlanDoc;
  day: number;
  base: Rehearsal;
  shown: Rehearsal;
  w: WhatIfChanges;
  onChange: (w: WhatIfChanges) => void;
  pending: boolean;
  editable: boolean;
  onSave: () => void;
  saving: boolean;
}) {
  const d = doc.days.find((x) => x.index === day) ?? doc.days[0];
  if (!d) return null;
  const worst = new Map<string, Severity>();
  for (const b of shown.breakpoints) {
    if (!b.stop_id || b.day_index !== d.index || b.rule_id === "backtracking")
      continue;
    const cur = worst.get(b.stop_id);
    if (!cur || RANK[b.severity] < RANK[cur]) worst.set(b.stop_id, b.severity);
  }
  const timing = new Map(shown.stops.map((s) => [s.stop_id, s]));
  const set = (patch: Partial<WhatIfChanges>) => onChange({ ...w, ...patch });
  const shift = w.shift[d.index] ?? 0;
  const dirty = hasChanges(w);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="display text-xl font-medium">What if</h2>
          <p className="mt-1 text-sm leading-relaxed text-ink-2">
            Change the day and it plays out again as you click. Nothing is saved
            until you choose.
          </p>
        </div>
        {dirty && (
          <button
            type="button"
            onClick={() => onChange(NO_CHANGES)}
            className="mt-1 inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-1 text-sm text-ink-2 hover:bg-paper-2 hover:text-ink"
          >
            <RotateCcw className="size-3.5" /> Reset
          </button>
        )}
      </div>

      <div>
        <p className="flex items-baseline gap-2">
          <span className="display text-lg font-medium">Day {d.index + 1}</span>
          <span className="text-sm text-ink-3">
            {fmtDate(d.date)}, the day on the playback bar
          </span>
        </p>
        <fieldset className="mt-3">
          <legend className="text-sm text-ink-2">Start the day</legend>
          <div className="mt-1.5 grid grid-cols-4 gap-1 rounded-xl bg-paper-2 p-1">
            {SHIFTS.map((s) => (
              <button
                key={s.v}
                type="button"
                aria-pressed={shift === s.v}
                onClick={() => set({ shift: { ...w.shift, [d.index]: s.v } })}
                className={clsx(
                  "rounded-lg px-1 py-1.5 text-xs font-medium leading-tight transition-colors",
                  shift === s.v
                    ? "bg-card text-ink shadow-sm"
                    : "text-ink-2 hover:text-ink",
                )}
              >
                {s.label}
              </button>
            ))}
          </div>
        </fieldset>
      </div>

      <ol
        className="divide-y divide-line border-y border-line"
        aria-label={`Stops on day ${d.index + 1}`}
      >
        {d.stops.map((s) => {
          const skipped = w.skip.includes(s.id);
          const ext = w.extend[s.id] ?? 0;
          const dur = Math.max(10, s.duration_min + ext);
          const tm = timing.get(s.id);
          const sev = worst.get(s.id);
          return (
            <li key={s.id} className="flex items-center gap-2 py-2.5">
              <span className="flex w-4 shrink-0 justify-center">
                {sev && !skipped && <SeverityMark severity={sev} />}
              </span>
              <div className={clsx("min-w-0 flex-1", skipped && "opacity-50")}>
                <p
                  className={clsx(
                    "truncate text-sm font-medium",
                    skipped && "line-through",
                  )}
                >
                  {s.name}
                </p>
                <p className="tabular text-xs text-ink-3">
                  {skipped
                    ? "Skipped"
                    : `${tm ? `${fmtClock(tm.start)}, ` : ""}${dur} min`}
                  {!skipped && ext !== 0 && (
                    <span className="text-ink-2">
                      {" "}
                      ({ext > 0 ? "+" : "−"}
                      {Math.abs(ext)})
                    </span>
                  )}
                </p>
              </div>
              {!skipped && (
                <div className="flex items-center rounded-lg border border-line bg-card">
                  <button
                    type="button"
                    aria-label={`15 minutes less at ${s.name}`}
                    disabled={dur <= 15}
                    onClick={() =>
                      set({ extend: { ...w.extend, [s.id]: ext - 15 } })
                    }
                    className="rounded-l-lg p-1.5 text-ink-2 hover:bg-paper-2 hover:text-ink disabled:opacity-30"
                  >
                    <Minus className="size-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label={`15 minutes more at ${s.name}`}
                    onClick={() =>
                      set({ extend: { ...w.extend, [s.id]: ext + 15 } })
                    }
                    className="rounded-r-lg border-l border-line p-1.5 text-ink-2 hover:bg-paper-2 hover:text-ink"
                  >
                    <Plus className="size-3.5" />
                  </button>
                </div>
              )}
              <button
                type="button"
                aria-pressed={skipped}
                aria-label={skipped ? `Put ${s.name} back` : `Skip ${s.name}`}
                onClick={() =>
                  set({
                    skip: skipped
                      ? w.skip.filter((x) => x !== s.id)
                      : [...w.skip, s.id],
                  })
                }
                className={clsx(
                  "w-14 shrink-0 rounded-lg py-1 text-xs font-medium",
                  skipped
                    ? "bg-ink text-white hover:bg-ink-2"
                    : "text-ink-2 ring-1 ring-line hover:bg-paper-2 hover:text-ink",
                )}
              >
                {skipped ? "Put back" : "Skip"}
              </button>
            </li>
          );
        })}
      </ol>

      {dirty && (
        <div
          className="sticky -bottom-4 -mx-4 -mb-4 border-t border-line bg-card/95 px-4 py-3 backdrop-blur sm:-bottom-5 sm:-mx-5 sm:-mb-5 sm:px-5"
          aria-live="polite"
        >
          <p className="flex items-center gap-2 text-sm">
            <span>
              Score{" "}
              <span
                className={clsx("tabular font-semibold", scoreTone(base.score))}
              >
                {base.score}
              </span>{" "}
              becomes{" "}
              <span
                className={clsx(
                  "tabular font-semibold",
                  scoreTone(shown.score),
                )}
              >
                {shown.score}
              </span>
            </span>
            {pending && (
              <Loader2
                aria-label="Rehearsing"
                className="size-3.5 animate-spin text-ink-3"
              />
            )}
          </p>
          <p className="mt-0.5 text-xs text-ink-3">
            {shown.counts.red}{" "}
            {shown.counts.red === 1 ? "thing breaks" : "things break"},{" "}
            {shown.counts.amber} tight, before it was {base.counts.red} and{" "}
            {base.counts.amber}.
          </p>
          {editable ? (
            <button
              type="button"
              disabled={saving || pending}
              onClick={onSave}
              className="mt-2.5 w-full rounded-lg bg-route py-2 text-sm font-medium text-white hover:brightness-110 disabled:opacity-60"
            >
              {saving ? "Saving" : "Make this the plan"}
            </button>
          ) : (
            <p className="mt-2 text-xs text-ink-2">
              Only the person who made this plan can save changes. Tell them
              what you found.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
