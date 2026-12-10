import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ChevronLeft, Loader2, Wrench } from "lucide-react";
import clsx from "clsx";
import { api, canEdit } from "../lib/api";
import type { Breakpoint, Fix, PlaceMedia, Rehearsal } from "../lib/types";
import { PhotoDialog } from "./Photo";
import { fmtClock, fmtDate } from "../lib/format";
import { SEVERITY, SeverityMark } from "./Severity";
import { DiffView } from "./DiffView";

export function BreakpointList({
  r,
  selected,
  onPick,
}: {
  r: Rehearsal;
  selected: string | null;
  onPick: (b: Breakpoint) => void;
}) {
  const days = [...new Set(r.breakpoints.map((b) => b.day_index))].sort(
    (a, b) => a - b,
  );
  if (!r.breakpoints.length)
    return (
      <div className="py-2">
        <p className="display text-xl font-medium">Nothing breaks.</p>
        <p className="mt-1 text-sm text-ink-2">
          The plan holds up minute by minute against hours, roads, light and
          budget.
        </p>
      </div>
    );
  return (
    <div className="space-y-6">
      {days.map((d) => {
        const date = r.sun.find((s) => s.day_index === d)?.date;
        return (
          <section key={d} aria-labelledby={`bp-day-${d}`}>
            <h3 id={`bp-day-${d}`} className="mb-1.5 flex items-baseline gap-2">
              <span className="display text-lg font-medium">Day {d + 1}</span>
              {date && (
                <span className="text-sm text-ink-3">{fmtDate(date)}</span>
              )}
            </h3>
            <ul>
              {r.breakpoints
                .filter((b) => b.day_index === d)
                .map((b) => {
                  const on = b.id === selected;
                  return (
                    <li key={b.id}>
                      <button
                        type="button"
                        onClick={() => onPick(b)}
                        aria-current={on || undefined}
                        className={clsx(
                          "relative grid w-full grid-cols-[4.25rem_1.25rem_minmax(0,1fr)] items-start gap-x-2 rounded-lg py-2.5 pl-2 pr-2 text-left text-sm transition-colors",
                          on
                            ? SEVERITY[b.severity].wash
                            : "hover:bg-paper-2/60",
                        )}
                      >
                        <span
                          aria-hidden
                          className={clsx(
                            "absolute inset-y-2 left-0 w-[3px] rounded-full",
                            on
                              ? b.severity === "red"
                                ? "bg-red"
                                : b.severity === "amber"
                                  ? "bg-amber"
                                  : "bg-tip"
                              : "bg-transparent",
                          )}
                        />
                        <span className="tabular pt-px text-xs text-ink-3">
                          {fmtClock(b.sim_time)}
                        </span>
                        <SeverityMark severity={b.severity} className="pt-px" />
                        <span className="min-w-0">
                          <span
                            className={clsx(
                              "block font-medium leading-snug",
                              b.severity === "tip" ? "text-ink-2" : "text-ink",
                            )}
                          >
                            {b.title}
                          </span>
                          <span className="block truncate text-ink-3">
                            {b.stop_name ?? b.message}
                          </span>
                        </span>
                      </button>
                    </li>
                  );
                })}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

export function BreakpointDetail({
  r,
  b,
  onBack,
  onApplied,
  photo,
}: {
  r: Rehearsal;
  b: Breakpoint;
  onBack: () => void;
  onApplied: (r: Rehearsal) => void;
  photo?: PlaceMedia;
}) {
  const [fixes, setFixes] = useState<Fix[] | null>(null);
  const [big, setBig] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const preview = r.id.startsWith("whatif_");
  const stale =
    !preview &&
    r.current_version !== undefined &&
    r.current_version !== r.plan_version;
  useEffect(() => {
    setFixes(null);
    setNote(null);
  }, [b.id]);
  const find = useMutation({
    mutationFn: () => api.fixes(r.id, b.id),
    onSuccess: (d) => {
      setFixes(d.fixes);
      setNote(d.message);
    },
    onError: (e: Error) => setNote(e.message),
  });
  const apply = useMutation({
    mutationFn: (f: Fix) => api.applyFix(f.id, r.plan_id),
    onSuccess: (d) => onApplied(d.rehearsal),
    onError: (e: Error) => setNote(e.message),
  });
  const s = SEVERITY[b.severity];
  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink"
      >
        <ChevronLeft className="size-4" /> All problems
      </button>
      {photo && (
        <button
          type="button"
          onClick={() => setBig(true)}
          aria-label={`Photo of ${b.stop_name ?? "this place"}`}
          className="group relative block h-24 w-full overflow-hidden rounded-2xl bg-paper-2 ring-1 ring-line"
        >
          <img
            src={photo.thumb}
            srcSet={`${photo.thumb} 240w, ${photo.image} 800w`}
            sizes="24rem"
            alt=""
            className="size-full object-cover transition-transform duration-500 group-hover:scale-105"
          />
          {b.stop_name && (
            <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-ink/70 to-transparent px-3 pb-2 pt-6 text-left text-sm font-medium text-white">
              {b.stop_name}
            </span>
          )}
        </button>
      )}
      {big && photo && (
        <PhotoDialog
          photo={{ ...photo, title: b.stop_name ?? photo.title ?? "Photo" }}
          onClose={() => setBig(false)}
        />
      )}
      <div className={clsx("rounded-2xl border p-4", s.wash, s.ring)}>
        <div className="flex items-center justify-between">
          <SeverityMark severity={b.severity} withLabel />
          <span className="tabular text-xs text-ink-3">
            Day {b.day_index + 1}, {fmtClock(b.sim_time)}
          </span>
        </div>
        <h3 className="display mt-2 text-2xl font-medium leading-tight">
          {b.title}
        </h3>
        <p className="mt-1.5 leading-relaxed text-ink-2">{b.message}</p>
      </div>
      {b.evidence.length > 0 && (
        <div>
          <h4 className="mb-2 text-sm font-medium">How we know</h4>
          <ul className="space-y-1.5 text-sm">
            {b.evidence.map((e, i) => (
              <li key={i} className="border-l-2 border-route/40 pl-3">
                <span>{e.label}</span>
                <span className="block text-xs text-ink-3">
                  {e.source}
                  {e.fetched_at ? `, checked ${e.fetched_at.slice(0, 10)}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {preview && b.severity !== "tip" && (
        <p className="text-sm text-ink-2">
          This is a what-if. Save it or reset it to look for fixes.
        </p>
      )}
      {!preview && b.severity !== "tip" && b.rule_id !== "unverified" && (
        <div className="space-y-3">
          {!fixes && (
            <button
              type="button"
              disabled={find.isPending || stale}
              onClick={() => find.mutate()}
              className="inline-flex items-center gap-2 rounded-lg bg-ink px-4 py-2 text-sm font-medium text-white hover:bg-ink-2 disabled:opacity-50"
            >
              {find.isPending ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Wrench className="size-4" />
              )}
              {find.isPending ? "Testing fixes" : "Find fixes"}
            </button>
          )}
          {stale && (
            <p className="text-sm text-ink-2">
              The plan changed after this rehearsal. Rehearse again to get
              fixes.
            </p>
          )}
          {note && <p className="text-sm text-ink-2">{note}</p>}
          {fixes?.map((f) => (
            <div
              key={f.id}
              className="space-y-3 rounded-2xl border border-line bg-card p-4 shadow-[0_8px_24px_-16px_rgb(19_32_42/0.3)]"
            >
              <div className="flex items-start justify-between gap-3">
                <p className="font-medium">{f.summary}</p>
                <span className="tabular shrink-0 text-sm text-route">
                  {f.score_before} to {f.score_after}
                </span>
              </div>
              <DiffView diff={f.diff} />
              {canEdit(r.plan_id) ? (
                <button
                  type="button"
                  disabled={apply.isPending}
                  onClick={() => apply.mutate(f)}
                  className="rounded-lg bg-route px-4 py-2 text-sm font-medium text-white hover:bg-route/90 disabled:opacity-50"
                >
                  {apply.isPending ? "Applying" : "Apply this fix"}
                </button>
              ) : (
                <p className="text-sm text-ink-3">
                  Only the person who made this plan can apply fixes.
                </p>
              )}
            </div>
          ))}
          {fixes && fixes.length > 0 && (
            <p className="text-xs text-ink-3">
              Each fix was re-rehearsed: it removes this problem and adds
              nothing that breaks.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
