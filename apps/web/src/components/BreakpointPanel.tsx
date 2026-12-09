import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ChevronLeft, Loader2, Wrench } from "lucide-react";
import clsx from "clsx";
import { api, canEdit } from "../lib/api";
import type { Breakpoint, Fix, Rehearsal } from "../lib/types";
import { fmtClock } from "../lib/format";
import { SEVERITY, SeverityMark } from "./Severity";
import { DiffView } from "./DiffView";

export function BreakpointList({ r, selected, onPick }: { r: Rehearsal; selected: string | null; onPick: (b: Breakpoint) => void }) {
  const days = [...new Set(r.breakpoints.map((b) => b.day_index))].sort((a, b) => a - b);
  if (!r.breakpoints.length) return <p className="text-sm text-ink-2">Nothing breaks. The plan holds up minute by minute.</p>;
  return (
    <div className="space-y-5">
      {days.map((d) => (
        <section key={d} aria-label={`Day ${d + 1}`}>
          <h3 className="mb-2 text-sm font-medium text-ink-3">Day {d + 1}</h3>
          <ul className="space-y-1.5">
            {r.breakpoints
              .filter((b) => b.day_index === d)
              .map((b) => (
                <li key={b.id}>
                  <button
                    type="button"
                    onClick={() => onPick(b)}
                    className={clsx(
                      "flex w-full items-start gap-2.5 rounded-lg border px-3 py-2 text-left text-sm",
                      b.id === selected ? clsx(SEVERITY[b.severity].wash, SEVERITY[b.severity].ring) : "border-transparent hover:bg-paper-2/70",
                    )}
                  >
                    <SeverityMark severity={b.severity} className="mt-0.5" />
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{b.title}</span>
                      <span className="block truncate text-ink-2">{b.stop_name ?? b.message}</span>
                    </span>
                    <span className="tabular shrink-0 text-xs text-ink-3">{fmtClock(b.sim_time)}</span>
                  </button>
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

export function BreakpointDetail({ r, b, onBack, onApplied }: { r: Rehearsal; b: Breakpoint; onBack: () => void; onApplied: (r: Rehearsal) => void }) {
  const [fixes, setFixes] = useState<Fix[] | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const stale = r.current_version !== undefined && r.current_version !== r.plan_version;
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
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink">
        <ChevronLeft className="size-4" /> All problems
      </button>
      <div className={clsx("rounded-xl border p-4", s.wash, s.ring)}>
        <SeverityMark severity={b.severity} withLabel />
        <h3 className="display mt-1 text-xl font-semibold">{b.title}</h3>
        <p className="mt-1 text-ink-2">{b.message}</p>
        <p className="tabular mt-2 text-xs text-ink-3">
          Day {b.day_index + 1}, {fmtClock(b.sim_time)}
        </p>
      </div>
      {b.evidence.length > 0 && (
        <div>
          <h4 className="mb-1.5 text-sm font-medium">How we know</h4>
          <ul className="space-y-1.5 text-sm">
            {b.evidence.map((e, i) => (
              <li key={i} className="border-l-2 border-line pl-3">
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
      {b.severity !== "tip" && b.rule_id !== "unverified" && (
        <div className="space-y-3">
          {!fixes && (
            <button
              type="button"
              disabled={find.isPending || stale}
              onClick={() => find.mutate()}
              className="inline-flex items-center gap-2 rounded-lg bg-ink px-4 py-2 text-sm font-medium text-white hover:bg-ink-2 disabled:opacity-50"
            >
              {find.isPending ? <Loader2 className="size-4 animate-spin" /> : <Wrench className="size-4" />}
              {find.isPending ? "Testing fixes" : "Find fixes"}
            </button>
          )}
          {stale && <p className="text-sm text-ink-2">The plan changed after this rehearsal. Rehearse again to get fixes.</p>}
          {note && <p className="text-sm text-ink-2">{note}</p>}
          {fixes?.map((f) => (
            <div key={f.id} className="space-y-3 rounded-xl border border-line bg-white p-4">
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
                <p className="text-sm text-ink-3">Only the person who made this plan can apply fixes.</p>
              )}
            </div>
          ))}
          {fixes && fixes.length > 0 && <p className="text-xs text-ink-3">Each fix was re-rehearsed: it removes this problem and adds nothing that breaks.</p>}
        </div>
      )}
    </div>
  );
}
