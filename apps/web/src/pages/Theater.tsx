import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, Loader2, Sparkles, X } from "lucide-react";
import { api, canEdit } from "../lib/api";
import { useClock } from "../lib/clock";
import type { FixAll, Rehearsal } from "../lib/types";
import { clockFromT } from "../lib/format";
import { TheaterMap } from "../components/TheaterMap";
import { SkyClock } from "../components/SkyClock";
import { Meters } from "../components/Meters";
import { PlaybackBar } from "../components/PlaybackBar";
import { BreakpointDetail, BreakpointList } from "../components/BreakpointPanel";
import { Counts, ScoreDial } from "../components/Severity";
import { DiffView } from "../components/DiffView";

function useAnimationLoop() {
  const playing = useClock((s) => s.playing);
  const tick = useClock((s) => s.tick);
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    const loop = (now: number) => {
      tick(Math.min(0.1, (now - last) / 1000));
      last = now;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [playing, tick]);
}

function FixAllDialog({ fix, onClose, onApply, applying, editable }: { fix: FixAll; onClose: () => void; onApply: () => void; applying: boolean; editable: boolean }) {
  return (
    <div className="fixed inset-0 z-30 flex items-end justify-center bg-ink/40 p-0 sm:items-center sm:p-6" role="dialog" aria-modal="true" aria-labelledby="fixall-title">
      <div className="max-h-[90dvh] w-full max-w-2xl overflow-y-auto rounded-t-2xl bg-paper p-6 shadow-xl sm:rounded-2xl">
        <div className="flex items-start justify-between">
          <h2 id="fixall-title" className="display text-2xl font-semibold">
            Fix everything that breaks
          </h2>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-full p-1 hover:bg-paper-2">
            <X className="size-5" />
          </button>
        </div>
        <p className="mt-2 text-ink-2">
          Score goes from <span className="tabular">{fix.score_before}</span> to <span className="tabular font-semibold text-route">{fix.score_after}</span>, with{" "}
          {fix.after_counts.red} breaking and {fix.after_counts.amber} tight.
        </p>
        <ol className="mt-4 space-y-2">
          {fix.steps.map((s, i) => (
            <li key={i} className="flex gap-3">
              <span className="tabular text-ink-3">{i + 1}.</span>
              <span className="flex-1">{s.summary}</span>
              <span className="tabular text-sm text-ink-3">
                {s.score_before} to {s.score_after}
              </span>
            </li>
          ))}
        </ol>
        <div className="mt-5">
          <DiffView diff={fix.diff.filter((d, i, all) => all.findIndex((x) => x.day_index === d.day_index) === i)} />
        </div>
        <div className="mt-6 flex gap-3">
          {editable ? (
            <button type="button" disabled={applying} onClick={onApply} className="rounded-lg bg-route px-5 py-2.5 font-medium text-white disabled:opacity-60">
              {applying ? "Applying" : "Apply all fixes"}
            </button>
          ) : (
            <p className="text-sm text-ink-3">Only the person who made this plan can apply fixes.</p>
          )}
          <button type="button" onClick={onClose} className="rounded-lg px-4 py-2.5 text-ink-2 hover:bg-paper-2">
            Keep the plan as it is
          </button>
        </div>
      </div>
    </div>
  );
}

export function TheaterView({ r, title, planId, backTo }: { r: Rehearsal; title: string; planId: string; backTo?: string }) {
  const qc = useQueryClient();
  const { t, selected, select, seek, load, dayAt } = useClock();
  const [fixAll, setFixAll] = useState<FixAll | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => load(r), [r, load]);
  useAnimationLoop();
  const now = clockFromT(r.trip_start, t);
  const day = dayAt(t);
  const meters = useMemo(() => {
    let m = r.timeline[0]?.meters;
    for (const e of r.timeline) if (e.t0 <= t) m = e.meters;
    return m;
  }, [r, t]);
  const bp = r.breakpoints.find((b) => b.id === selected) ?? null;
  const onApplied = (next: Rehearsal) => {
    qc.setQueryData(["rehearsal", next.id], next);
    qc.invalidateQueries({ queryKey: ["plan", planId] });
    setFixAll(null);
  };
  const proposeAll = useMutation({
    mutationFn: () => api.fixAll(r.id),
    onSuccess: (d) => (d.fix ? setFixAll(d.fix) : setMsg(d.message ?? "No verified fixes.")),
    onError: (e: Error) => setMsg(e.message),
  });
  const applyAll = useMutation({
    mutationFn: () => api.applyFix(fixAll!.id, planId),
    onSuccess: (d) => onApplied({ ...d.rehearsal, current_version: d.rehearsal.plan_version }),
    onError: (e: Error) => setMsg(e.message),
  });
  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-3 border-b border-line bg-white px-4 py-2.5 sm:px-6">
        {backTo && (
          <Link to={backTo} className="rounded-full p-1 text-ink-2 hover:bg-paper-2" aria-label="Back to the plan">
            <ChevronLeft className="size-5" />
          </Link>
        )}
        <h1 className="display min-w-0 flex-1 truncate text-lg font-semibold">{title}</h1>
        <span className="hidden sm:block">
          <Counts counts={r.counts} />
        </span>
        <div className="flex items-baseline gap-1.5">
          <ScoreDial score={r.score} />
          <span className="hidden text-xs text-ink-3 sm:inline">Reality Score, {Math.round(r.confidence * 100)}% of facts verified</span>
        </div>
        {r.counts.red > 0 && (
          <button
            type="button"
            disabled={proposeAll.isPending}
            onClick={() => proposeAll.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-ink px-3 py-1.5 text-sm font-medium text-white hover:bg-ink-2 disabled:opacity-60"
          >
            {proposeAll.isPending ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
            Fix all
          </button>
        )}
      </header>
      {msg && (
        <p role="status" className="bg-amber-wash px-6 py-2 text-sm">
          {msg}{" "}
          <button className="underline" onClick={() => setMsg(null)}>
            Dismiss
          </button>
        </p>
      )}
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <aside className="order-2 flex min-h-0 flex-col gap-5 overflow-y-auto border-line bg-white p-4 lg:order-1 lg:w-[400px] lg:border-r sm:p-5">
          <SkyClock now={now} sun={r.sun.find((s) => s.day_index === day)} />
          {meters && <Meters m={meters} />}
          <div className="border-t border-line pt-4">
            {bp ? (
              <BreakpointDetail r={r} b={bp} onBack={() => select(null)} onApplied={(n) => onApplied({ ...n, current_version: n.plan_version })} />
            ) : (
              <BreakpointList
                r={r}
                selected={selected}
                onPick={(b) => {
                  select(b.id);
                  seek(b.t);
                }}
              />
            )}
          </div>
        </aside>
        <div className="order-1 h-[45dvh] min-h-0 lg:order-2 lg:h-auto lg:flex-1">
          <TheaterMap
            r={r}
            t={t}
            day={day}
            selected={selected}
            onSelect={(b) => {
              select(b.id);
              seek(b.t);
            }}
          />
        </div>
      </div>
      <PlaybackBar r={r} />
      {fixAll && <FixAllDialog fix={fixAll} onClose={() => setFixAll(null)} onApply={() => applyAll.mutate()} applying={applyAll.isPending} editable={canEdit(planId)} />}
    </div>
  );
}

export function Theater() {
  const { id = "" } = useParams();
  const plan = useQuery({ queryKey: ["plan", id], queryFn: () => api.plan(id) });
  const rid = plan.data?.rehearsal_id;
  const reh = useQuery({ queryKey: ["rehearsal", rid], queryFn: () => api.rehearsal(rid!), enabled: Boolean(rid) });
  if (plan.isError) return <p className="p-8 text-red">{(plan.error as Error).message}</p>;
  if (plan.data && plan.data.status === "parsing") return <p className="p-8">Still reading this plan. <Link className="underline" to={`/p/${id}`}>Watch progress</Link></p>;
  if (!reh.data || !plan.data) return <p className="p-8 text-ink-3">Setting the stage</p>;
  return <TheaterView r={reh.data} title={plan.data.doc?.title ?? plan.data.title} planId={id} backTo={`/p/${id}`} />;
}
