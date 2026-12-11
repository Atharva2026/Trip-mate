import { usePlaces } from "../lib/places";
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Check,
  ChevronLeft,
  Image as ImageIcon,
  Keyboard,
  Loader2,
  Sparkles,
  X,
} from "lucide-react";
import { api, canEdit, type WhatIfChanges } from "../lib/api";
import { useClock } from "../lib/clock";
import type { Breakpoint, FixAll, PlanDoc, Rehearsal } from "../lib/types";
import { clockFromT } from "../lib/format";
import { SkyClock } from "../components/SkyClock";
import { Meters } from "../components/Meters";
import { PlaybackBar } from "../components/PlaybackBar";
import {
  BreakpointDetail,
  BreakpointList,
} from "../components/BreakpointPanel";
import { Counts } from "../components/Severity";
import { ScoreButton } from "../components/ScoreBreakdown";
import { ScoreRing, Skeleton } from "../components/ui";
import { hasChanges, NO_CHANGES, WhatIfPanel } from "../components/WhatIfPanel";
import { DiffView } from "../components/DiffView";
import { PostcardDialog } from "../components/Postcard";
import { LoadFailed } from "./NotFound";

// The map engine is the biggest download in the app; only this page needs it.
const TheaterMap = lazy(() =>
  import("../components/TheaterMap").then((m) => ({ default: m.TheaterMap })),
);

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

function FixAllDialog({
  fix,
  onClose,
  onApply,
  applying,
  editable,
}: {
  fix: FixAll;
  onClose: () => void;
  onApply: () => void;
  applying: boolean;
  editable: boolean;
}) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !applying) onClose();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose, applying]);
  return (
    <div
      className="fixed inset-0 z-30 flex items-end justify-center bg-ink/40 p-0 backdrop-blur-sm sm:items-center sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="fixall-title"
    >
      <div className="pop-in max-h-[90dvh] w-full max-w-2xl overflow-y-auto rounded-t-[var(--radius-panel)] bg-paper p-6 shadow-[var(--shadow-pop)] sm:rounded-[var(--radius-panel)] sm:p-8">
        <div className="flex items-start justify-between">
          <h2 id="fixall-title" className="h-section text-3xl">
            Fix everything that breaks
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-full p-1 hover:bg-paper-2"
          >
            <X className="size-5" />
          </button>
        </div>
        <div className="card mt-5 flex flex-wrap items-center gap-x-6 gap-y-4 p-5">
          <ScoreRing score={fix.score_before} size={76} label="Now" />
          <ArrowRight aria-hidden className="mb-5 size-5 text-ink-3" />
          <ScoreRing
            score={fix.score_after}
            size={96}
            label="After the fixes"
            delay={250}
          />
          <p className="min-w-40 flex-1 text-sm leading-relaxed text-ink-2">
            {fix.steps.length} {fix.steps.length === 1 ? "change" : "changes"},
            each re-rehearsed. Left over:{" "}
            <span
              className={
                fix.after_counts.red
                  ? "font-semibold text-red"
                  : "font-semibold text-route"
              }
            >
              {fix.after_counts.red} breaking
            </span>
            ,{" "}
            <span
              className={
                fix.after_counts.amber
                  ? "font-semibold text-amber"
                  : "font-semibold text-route"
              }
            >
              {fix.after_counts.amber} tight
            </span>
            .
          </p>
        </div>
        <ol className="mt-5 space-y-2">
          {fix.steps.map((s, i) => (
            <li
              key={i}
              className="tile flex items-center gap-3 bg-card px-4 py-3"
            >
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-route-wash text-xs font-semibold text-route">
                {i + 1}
              </span>
              <span className="flex-1 text-sm">{s.summary}</span>
              <span className="badge badge-route shrink-0 tabular-nums">
                {s.score_before}
                <ArrowRight className="size-3" aria-label="to" />
                {s.score_after}
              </span>
            </li>
          ))}
        </ol>
        <div className="mt-5">
          <DiffView
            diff={fix.diff.filter(
              (d, i, all) =>
                all.findIndex((x) => x.day_index === d.day_index) === i,
            )}
          />
        </div>
        <div className="mt-6 flex flex-wrap items-center gap-3">
          {editable ? (
            <button
              type="button"
              disabled={applying}
              onClick={onApply}
              className="btn btn-teal btn-lg"
            >
              {applying ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Check className="size-4" />
              )}
              {applying ? "Applying" : "Apply all fixes"}
            </button>
          ) : (
            <p className="text-sm text-ink-3">
              Only the person who made this plan can apply fixes.
            </p>
          )}
          <button type="button" onClick={onClose} className="btn btn-ghost">
            Keep the plan as it is
          </button>
        </div>
      </div>
    </div>
  );
}

const KEYS: [string, string][] = [
  ["Space or K", "Play or pause"],
  ["← →", "15 minutes back or forward (Shift: an hour)"],
  ["N  P", "Next or previous problem"],
  ["1 to 9", "Jump to that day"],
  ["W", "What if"],
  ["Esc", "Close"],
  ["?", "These shortcuts"],
];

function KeyHelp({ onClose }: { onClose: () => void }) {
  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-ink/30 p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="keys-title"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm rounded-2xl bg-card p-5 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 id="keys-title" className="display text-xl font-medium">
            Keyboard
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-full p-1 hover:bg-paper-2"
          >
            <X className="size-5" />
          </button>
        </div>
        <dl className="mt-3 space-y-2 text-sm">
          {KEYS.map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between gap-4">
              <dt>
                <kbd className="rounded-md border border-line bg-paper px-1.5 py-0.5 font-mono text-xs">
                  {k}
                </kbd>
              </dt>
              <dd className="text-right text-ink-2">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}

export function TheaterView({
  r,
  title,
  planId,
  backTo,
  doc,
}: {
  r: Rehearsal;
  title: string;
  planId: string;
  backTo?: string;
  doc?: PlanDoc | null;
}) {
  const media = usePlaces(planId);
  const qc = useQueryClient();
  const { t, selected, select, seek, load, dayAt } = useClock();
  const [fixAll, setFixAll] = useState<FixAll | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [tab, setTab] = useState<"problems" | "whatif">("problems");
  const [help, setHelp] = useState(false);
  const [card, setCard] = useState(false);
  const [w, setW] = useState<WhatIfChanges>(NO_CHANGES);
  const [preview, setPreview] = useState<{
    rehearsal: Rehearsal;
    doc: PlanDoc;
  } | null>(null);
  const [pending, setPending] = useState(false);
  const dirty = hasChanges(w);

  // Re-rehearse the variation as it changes. The engine is fast, so a short
  // debounce is enough to merge a burst of clicks.
  useEffect(() => {
    if (!dirty) {
      setPreview(null);
      setPending(false);
      return;
    }
    let live = true;
    setPending(true);
    const h = window.setTimeout(() => {
      api
        .whatIf(planId, w)
        .then((d) => live && (setPreview(d), setPending(false)))
        .catch((e: Error) => live && (setMsg(e.message), setPending(false)));
    }, 120);
    return () => {
      live = false;
      window.clearTimeout(h);
    };
  }, [w, planId, dirty]);

  const shown = preview?.rehearsal ?? r;
  const loadedFor = useRef<string | null>(null);
  useEffect(() => {
    load(shown, loadedFor.current === planId);
    loadedFor.current = planId;
  }, [shown, planId, load]);
  useAnimationLoop();

  const now = clockFromT(shown.trip_start, t);
  const day = dayAt(t);
  const meters = useMemo(() => {
    let m = shown.timeline[0]?.meters;
    for (const e of shown.timeline) if (e.t0 <= t) m = e.meters;
    return m;
  }, [shown, t]);
  const bp = shown.breakpoints.find((b) => b.id === selected) ?? null;
  const pick = (b: Breakpoint) => {
    setTab("problems");
    select(b.id);
    seek(b.t);
  };

  // Keyboard: the theater is a player, so it behaves like one.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        el.closest("input, textarea, select, [contenteditable='true']")
      )
        return;
      const c = useClock.getState();
      const probs = shown.breakpoints
        .filter((b) => b.severity !== "tip")
        .sort((a, b) => a.t - b.t);
      const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
      if (k === " " || k === "k") {
        if (k === " " && el.closest("button, a, [role='tab']")) return;
        e.preventDefault();
        c.setPlaying(!c.playing);
      } else if (k === "ArrowLeft" || k === "ArrowRight") {
        if (el.closest("[role='tablist']")) return;
        e.preventDefault();
        const step = (e.shiftKey ? 60 : 15) * (k === "ArrowLeft" ? -1 : 1);
        const lo = c.days[0]?.t0 ?? 0;
        const hi = c.days[c.days.length - 1]?.t1 ?? 0;
        c.seek(Math.min(hi, Math.max(lo, c.t + step)));
      } else if (k === "n" || k === "p") {
        const next =
          k === "n"
            ? probs.find((b) => b.t > c.t + 0.5)
            : [...probs].reverse().find((b) => b.t < c.t - 0.5);
        if (next) pick(next);
      } else if (/^[1-9]$/.test(k)) {
        const d = c.days[Number(k) - 1];
        if (d) c.seek(d.t0);
      } else if (k === "w" && doc) {
        setTab((x) => (x === "whatif" ? "problems" : "whatif"));
      } else if (k === "?") {
        setHelp((h) => !h);
      } else if (k === "Escape") {
        if (help) setHelp(false);
        else if (c.selected) c.select(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const onApplied = (next: Rehearsal) => {
    qc.setQueryData(["rehearsal", next.id], next);
    qc.invalidateQueries({ queryKey: ["plan", planId] });
    setFixAll(null);
  };
  const proposeAll = useMutation({
    mutationFn: () => api.fixAll(r.id),
    onSuccess: (d) =>
      d.fix ? setFixAll(d.fix) : setMsg(d.message ?? "No verified fixes."),
    onError: (e: Error) => setMsg(e.message),
  });
  const applyAll = useMutation({
    mutationFn: () => api.applyFix(fixAll!.id, planId),
    onSuccess: (d) =>
      onApplied({ ...d.rehearsal, current_version: d.rehearsal.plan_version }),
    onError: (e: Error) => setMsg(e.message),
  });
  const saveWhatIf = useMutation({
    mutationFn: () =>
      api.patchPlan(planId, {
        doc: preview!.doc,
        base_version: r.plan_version,
      }),
    onSuccess: (d) => {
      onApplied({ ...d.rehearsal, current_version: d.rehearsal.plan_version });
      setW(NO_CHANGES);
      setTab("problems");
      setMsg(`Saved. The plan now scores ${d.rehearsal.score}.`);
    },
    onError: (e: Error) => setMsg(e.message),
  });
  const open = shown.counts.red + shown.counts.amber;
  return (
    <div className="flex h-dvh flex-col">
      <header className="relative z-20 flex items-center gap-2 border-b border-line bg-card/95 px-3 py-2 shadow-[0_8px_24px_-20px_rgb(26_34_56/0.5)] backdrop-blur sm:gap-3 sm:px-5">
        {backTo && (
          <Link
            to={backTo}
            className="btn btn-icon btn-ghost"
            aria-label="Back to the plan"
          >
            <ChevronLeft className="size-5" />
          </Link>
        )}
        <h1 className="display min-w-0 flex-1 truncate text-lg font-semibold">
          {title}
          {dirty && (
            <span className="ml-2 align-middle text-xs font-normal text-ink-3">
              what-if, not saved
            </span>
          )}
        </h1>
        <span className="hidden sm:block">
          <Counts counts={shown.counts} />
        </span>
        <div className="sm:border-l sm:border-line sm:pl-2">
          <ScoreButton r={shown} base={preview ? r.score : undefined} />
        </div>
        {r.counts.red > 0 && !dirty && (
          <button
            type="button"
            disabled={proposeAll.isPending}
            onClick={() => proposeAll.mutate()}
            className="btn btn-sm btn-primary"
          >
            {proposeAll.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Sparkles className="size-4" />
            )}
            Fix all
          </button>
        )}
        <button
          type="button"
          onClick={() => setCard(true)}
          className="btn btn-icon btn-ghost hidden sm:inline-flex"
          aria-label="Make a postcard"
          title="Make a postcard"
        >
          <ImageIcon className="size-5" />
        </button>
        <button
          type="button"
          onClick={() => setHelp(true)}
          className="btn btn-icon btn-ghost hidden lg:inline-flex"
          aria-label="Keyboard shortcuts"
          title="Keyboard shortcuts"
        >
          <Keyboard className="size-5" />
        </button>
      </header>
      {msg && (
        <p
          role="status"
          className="pop-in flex items-center justify-between gap-3 bg-amber-wash px-5 py-2 text-sm"
        >
          {msg}
          <button className="btn btn-sm btn-ghost" onClick={() => setMsg(null)}>
            Dismiss
          </button>
        </p>
      )}
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <aside className="order-2 flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto overscroll-contain border-line bg-card p-4 lg:order-1 lg:w-[400px] lg:flex-none lg:border-r sm:p-5">
          <SkyClock
            now={now}
            sun={shown.sun.find((s) => s.day_index === day)}
          />
          {meters && <Meters m={meters} />}
          <div className="border-t border-line pt-4">
            {doc && (
              <div
                role="tablist"
                aria-label="Sidebar"
                className="seg mb-4 grid w-full grid-cols-2"
              >
                {(
                  [
                    ["problems", `Problems${open ? ` (${open})` : ""}`],
                    ["whatif", "What if"],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    role="tab"
                    type="button"
                    aria-selected={tab === id}
                    onClick={() => setTab(id)}
                    className="relative"
                  >
                    {label}
                    {id === "whatif" && dirty && (
                      <span
                        aria-label="has changes"
                        className="absolute right-3 top-1/2 size-1.5 -translate-y-1/2 rounded-full bg-route"
                      />
                    )}
                  </button>
                ))}
              </div>
            )}
            {tab === "whatif" && doc ? (
              <WhatIfPanel
                doc={doc}
                day={day}
                base={r}
                shown={shown}
                w={w}
                onChange={setW}
                pending={pending}
                editable={canEdit(planId)}
                onSave={() => saveWhatIf.mutate()}
                saving={saveWhatIf.isPending}
              />
            ) : bp ? (
              <BreakpointDetail
                r={shown}
                b={bp}
                photo={bp.stop_id ? media.data?.stops[bp.stop_id] : undefined}
                onBack={() => select(null)}
                onApplied={(n) =>
                  onApplied({ ...n, current_version: n.plan_version })
                }
              />
            ) : (
              <BreakpointList r={shown} selected={selected} onPick={pick} />
            )}
          </div>
        </aside>
        <div className="order-1 h-[34dvh] min-h-0 sm:h-[45dvh] lg:order-2 lg:h-auto lg:flex-1">
          <Suspense fallback={<Skeleton className="size-full rounded-none" />}>
            <TheaterMap
              r={shown}
              t={t}
              day={day}
              selected={selected}
              onSelect={pick}
            />
          </Suspense>
        </div>
      </div>
      <PlaybackBar r={shown} />
      {fixAll && (
        <FixAllDialog
          fix={fixAll}
          onClose={() => setFixAll(null)}
          onApply={() => applyAll.mutate()}
          applying={applyAll.isPending}
          editable={canEdit(planId)}
        />
      )}
      {help && <KeyHelp onClose={() => setHelp(false)} />}
      {card && (
        <PostcardDialog r={r} title={title} onClose={() => setCard(false)} />
      )}
    </div>
  );
}

export function Theater() {
  const { id = "" } = useParams();
  const plan = useQuery({
    queryKey: ["plan", id],
    queryFn: () => api.plan(id),
  });
  const rid = plan.data?.rehearsal_id;
  const reh = useQuery({
    queryKey: ["rehearsal", rid],
    queryFn: () => api.rehearsal(rid!),
    enabled: Boolean(rid),
  });
  if (plan.isError) return <LoadFailed error={plan.error} />;
  if (plan.data && plan.data.status === "parsing")
    return (
      <p className="p-8">
        Still reading this plan.{" "}
        <Link className="underline" to={`/p/${id}`}>
          Watch progress
        </Link>
      </p>
    );
  if (!reh.data || !plan.data)
    return (
      <div
        className="flex h-dvh flex-col"
        aria-busy="true"
        aria-label="Setting the stage"
      >
        <div className="flex items-center gap-3 border-b border-line bg-card px-5 py-3">
          <Skeleton className="h-6 w-56" />
          <Skeleton className="ml-auto h-8 w-24 rounded-full" />
        </div>
        <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
          <div className="order-2 space-y-3 bg-card p-5 lg:order-1 lg:w-[400px]">
            <Skeleton className="h-36 rounded-[var(--radius-card)]" />
            <Skeleton className="h-16" />
            <Skeleton className="h-20" />
            <Skeleton className="h-20" />
          </div>
          <Skeleton className="order-1 h-[34dvh] flex-none rounded-none sm:h-[45dvh] lg:flex-1 lg:h-auto" />
        </div>
        <div className="border-t border-line bg-card p-4">
          <Skeleton className="h-12" />
        </div>
      </div>
    );
  return (
    <TheaterView
      r={reh.data}
      title={plan.data.doc?.title ?? plan.data.title}
      planId={id}
      backTo={`/p/${id}`}
      doc={plan.data.doc}
    />
  );
}
