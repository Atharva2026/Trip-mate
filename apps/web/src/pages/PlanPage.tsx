import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarPlus,
  Check,
  Clock,
  Columns2,
  Image as ImageIcon,
  Loader2,
  MapPinned,
  Pencil,
  Play,
  Printer,
  Users,
} from "lucide-react";
import clsx from "clsx";
import { api, canEdit } from "../lib/api";
import type {
  Breakpoint,
  LeaveBy,
  PlaceMedia,
  PlanDoc,
  PlanRow,
  Rehearsal,
  StepEvent,
} from "../lib/types";
import { usePlaces } from "../lib/places";
import { PhotoThumb } from "../components/Photo";
import { NearbyPlaces } from "../components/NearbyPlaces";
import { Checklist } from "../components/Checklist";
import { TripReview } from "../components/TripReview";
import { RainPlans } from "../components/RainPlans";
import { downloadIcs } from "../lib/ics";
import { PostcardDialog } from "../components/Postcard";
import { fmtClock, fmtDate, fmtHHMM, inr, minutesOfDay } from "../lib/format";
import { ScoreStamp, SEVERITY, SeverityMark } from "../components/Severity";
import { GrowBar, SeverityBadge, Skeleton } from "../components/ui";
import { ShareButton } from "./Squad";

function Progress({ plan, onDone }: { plan: PlanRow; onDone: () => void }) {
  const [steps, setSteps] = useState<[string, string][]>([]);
  const [state, setState] = useState<
    Record<string, { status: string; detail?: string | null }>
  >({});
  const [sub, setSub] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const es = new EventSource(`/api/plans/${plan.id}/stream`);
    es.onmessage = (m) => {
      const ev: StepEvent = JSON.parse(m.data);
      if (ev.type === "hello" && ev.steps) setSteps(ev.steps);
      if (ev.type === "step" && ev.step)
        setState((s) => ({
          ...s,
          [ev.step!]: { status: ev.status!, detail: ev.detail },
        }));
      if (ev.type === "resolve") setSub(`Looking up ${ev.name}`);
      if (ev.type === "route") setSub("Routing a leg");
      if (ev.type === "weather") setSub("Fetching the forecast");
      if (ev.type === "done") {
        es.close();
        onDone();
      }
      if (ev.type === "error") {
        setError(ev.message ?? "Something went wrong.");
        es.close();
      }
    };
    es.onerror = () => es.close();
    return () => es.close();
  }, [plan.id, onDone]);
  const shown = steps.filter(([k]) => state[k] || k !== "drafter");
  return (
    <div className="mx-auto max-w-2xl px-4 pt-12 sm:px-8">
      <h1 className="display text-3xl font-medium">Reading your plan</h1>
      <ol className="mt-8 space-y-4">
        {shown.map(([k, label], i) => {
          const s = state[k];
          const done = s?.status === "done";
          const active = s?.status === "start";
          return (
            <li key={k} className="flex gap-4">
              <span
                className={clsx(
                  "tabular mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-full text-sm",
                  done
                    ? "bg-route text-white"
                    : active
                      ? "bg-ink text-white"
                      : "bg-paper-2 text-ink-3",
                )}
              >
                {done ? (
                  <Check className="size-4" />
                ) : active ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  i + 1
                )}
              </span>
              <div>
                <div className={clsx(!s && "text-ink-3")}>{label}</div>
                {(s?.detail || (active && sub)) && (
                  <div className="text-sm text-ink-2">{s?.detail ?? sub}</div>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      {error && (
        <p role="alert" className="mt-8 rounded-lg bg-red-wash p-4 text-red">
          {error}{" "}
          <Link to="/" className="underline">
            Try again
          </Link>
        </p>
      )}
    </div>
  );
}

function DayEditor({
  doc,
  onSave,
  saving,
}: {
  doc: PlanDoc;
  onSave: (d: PlanDoc) => void;
  saving: boolean;
}) {
  const [draft, setDraft] = useState<PlanDoc>(doc);
  const set = (di: number, si: number, patch: Record<string, unknown>) =>
    setDraft((d) => ({
      ...d,
      days: d.days.map((day, i) =>
        i !== di
          ? day
          : {
              ...day,
              stops: day.stops.map((s, j) =>
                j === si ? { ...s, ...patch } : s,
              ),
            },
      ),
    }));
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSave(draft);
      }}
    >
      <label className="mb-6 flex items-center gap-3 text-sm">
        Trip starts
        <input
          type="date"
          value={draft.days[0]?.date}
          onChange={(e) => {
            const start = new Date(e.target.value + "T00:00:00Z");
            if (isNaN(+start)) return;
            setDraft((d) => ({
              ...d,
              start_date: e.target.value,
              days: d.days.map((day, i) => ({
                ...day,
                date: new Date(+start + i * 86400000)
                  .toISOString()
                  .slice(0, 10),
              })),
            }));
          }}
          className="rounded-md border border-line bg-card px-2 py-1"
        />
      </label>
      <DayList doc={draft} edit={{ set }} />
      <div className="sticky bottom-0 mt-6 flex gap-3 bg-paper/95 py-3 backdrop-blur">
        <button
          type="submit"
          disabled={saving}
          className="rounded-full bg-ink px-4 py-2 font-medium text-white disabled:opacity-60"
        >
          {saving ? "Saving and rehearsing" : "Save and rehearse again"}
        </button>
      </div>
    </form>
  );
}

const WORST = { red: 0, amber: 1, tip: 2 } as const;

function LeaveByLine({ l, why }: { l: LeaveBy; why: boolean }) {
  const tight = l.slack_min <= 15;
  return (
    <p
      className={clsx(
        "mt-1 flex items-start gap-1.5 text-sm",
        tight ? "text-amber" : "text-ink-3",
      )}
    >
      <Clock className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      <span>
        <span className={clsx("font-medium", !tight && "text-ink-2")}>
          Leave by {fmtClock(l.leave_by)}
        </span>
        {why || tight ? `, or ${l.because.reason}.` : ""}
      </span>
    </p>
  );
}

function DayList({
  doc,
  r,
  edit,
  photos,
  leave,
}: {
  doc: PlanDoc;
  r?: Rehearsal;
  photos?: Record<string, PlaceMedia>;
  leave?: Record<string, LeaveBy>;
  edit?: {
    set: (di: number, si: number, patch: Record<string, unknown>) => void;
  };
}) {
  const timing = new globalThis.Map(
    (r?.stops ?? []).map((t) => [t.stop_id, t]),
  );
  const byStop = new globalThis.Map<string, Breakpoint[]>();
  for (const b of r?.breakpoints ?? []) {
    if (!b.stop_id || b.rule_id === "backtracking") continue;
    byStop.set(b.stop_id, [...(byStop.get(b.stop_id) ?? []), b]);
  }
  return (
    <div className="space-y-12">
      {doc.days.map((d, di) => (
        <section key={d.index} aria-labelledby={`day-${d.index}`}>
          <h2
            id={`day-${d.index}`}
            className="flex flex-wrap items-baseline gap-x-3 border-b-2 border-dashed border-route/30 pb-2"
          >
            <span className="display text-3xl font-semibold">
              Day {d.index + 1}
            </span>
            <span className="text-ink-2">{fmtDate(d.date)}</span>
            {d.note && (
              <span className="ml-auto text-sm text-ink-3">
                Staying at {d.note}
              </span>
            )}
          </h2>
          <ol className="mt-2">
            {d.stops.map((s, si) => {
              const tm = timing.get(s.id);
              const bps = (byStop.get(s.id) ?? []).sort(
                (a, b) => WORST[a.severity] - WORST[b.severity],
              );
              const worst = bps[0]?.severity;
              const planned = s.planned_start;
              const drift =
                tm && planned
                  ? minutesOfDay(tm.start) -
                    (Number(planned.slice(0, 2)) * 60 +
                      Number(planned.slice(3, 5)))
                  : 0;
              return (
                <li
                  key={s.id}
                  className="relative grid grid-cols-[4.75rem_1.5rem_minmax(0,1fr)] gap-x-2 py-3"
                >
                  {edit ? (
                    <input
                      type="time"
                      aria-label={`Start time for ${s.name}`}
                      value={s.planned_start ?? ""}
                      onChange={(e) =>
                        edit.set(di, si, {
                          planned_start: e.target.value || null,
                        })
                      }
                      className="tabular h-8 w-[4.75rem] rounded-md border border-line bg-card px-1 text-xs"
                    />
                  ) : (
                    <span className="tabular pt-0.5 text-sm text-ink-2">
                      {planned
                        ? fmtHHMM(planned)
                        : tm
                          ? fmtClock(tm.start)
                          : ""}
                    </span>
                  )}
                  <span aria-hidden className="relative flex justify-center">
                    <span
                      className={clsx(
                        "absolute w-px bg-line",
                        si === 0 ? "top-3" : "-top-3",
                        si === d.stops.length - 1 ? "h-3" : "bottom-[-0.75rem]",
                      )}
                    />
                    <span
                      className={clsx(
                        "relative mt-1.5 size-2.5 rounded-full ring-4 ring-paper",
                        worst === "red"
                          ? "bg-red"
                          : worst === "amber"
                            ? "bg-amber"
                            : "bg-route",
                      )}
                    />
                  </span>
                  <div className="flex min-w-0 items-start gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                        <span className="font-medium">{s.name}</span>
                        {edit ? (
                          <label className="text-sm text-ink-2">
                            <input
                              type="number"
                              min={0}
                              max={720}
                              step={5}
                              value={s.duration_min}
                              onChange={(e) =>
                                edit.set(di, si, {
                                  duration_min: Number(e.target.value),
                                })
                              }
                              className="tabular w-16 rounded-md border border-line bg-card px-1.5 py-0.5"
                            />{" "}
                            min
                          </label>
                        ) : (
                          <span className="text-sm text-ink-3">
                            {s.duration_min} min
                            {s.cost_pp ? `, ${inr(s.cost_pp)}` : ""}
                            {!s.place.resolved && ", location not found"}
                          </span>
                        )}
                      </div>
                      {!edit && photos?.[s.id]?.description && (
                        <p className="mt-0.5 line-clamp-2 text-sm text-ink-3 first-letter:uppercase">
                          {photos[s.id].description}
                        </p>
                      )}
                      {!edit && tm && Math.abs(drift) >= 10 && (
                        <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-ink-2">
                          <span
                            className={clsx(
                              "badge",
                              drift > 0 ? "badge-amber" : "badge-quiet",
                            )}
                          >
                            {Math.abs(Math.round(drift))} min{" "}
                            {drift > 0 ? "late" : "early"}
                          </span>
                          Plays out at{" "}
                          <span className="tabular-nums">
                            {fmtClock(tm.start)}
                          </span>
                        </p>
                      )}
                      {!edit &&
                        bps.map((b) => (
                          <div
                            key={b.id}
                            className={clsx(
                              "alert mt-2",
                              b.severity === "red"
                                ? "alert-red"
                                : b.severity === "amber"
                                  ? "alert-amber"
                                  : "",
                            )}
                          >
                            <div className="flex flex-wrap items-center gap-2">
                              <SeverityBadge
                                severity={b.severity}
                                className="bg-card/70"
                              />
                              <span
                                className={clsx(
                                  "font-semibold",
                                  SEVERITY[b.severity].text,
                                )}
                              >
                                {b.title}
                              </span>
                            </div>
                            <p className="mt-1 text-ink-2">{b.message}</p>
                          </div>
                        ))}
                      {!edit && leave?.[s.id] && (
                        <LeaveByLine
                          l={leave[s.id]}
                          why={(() => {
                            // Say why only when the reason changes from the stop before.
                            const prev = d.stops
                              .slice(0, si)
                              .reverse()
                              .find((x) => leave[x.id]);
                            return (
                              !prev ||
                              leave[prev.id].because.reason !==
                                leave[s.id].because.reason
                            );
                          })()}
                        />
                      )}
                      {s.source_ref && !edit && (
                        <p className="mt-1 text-sm italic text-ink-3">
                          “{s.source_ref}”
                        </p>
                      )}
                    </div>
                    {!edit && photos?.[s.id] && (
                      <PhotoThumb
                        className="-my-1 h-12 w-16 sm:h-14 sm:w-20"
                        photo={{
                          ...photos[s.id],
                          title: s.name,
                          description: photos[s.id].description,
                          wikipedia: photos[s.id].wikipedia,
                        }}
                      />
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      ))}
    </div>
  );
}

export function PlanPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [card, setCard] = useState(false);
  const plan = useQuery({
    queryKey: ["plan", id],
    queryFn: () => api.plan(id),
    refetchInterval: (q) => (q.state.data?.status === "parsing" ? 4000 : false),
  });
  const rid = plan.data?.rehearsal_id;
  const reh = useQuery({
    queryKey: ["rehearsal", rid],
    queryFn: () => api.rehearsal(rid!),
    enabled: Boolean(rid),
  });
  const media = usePlaces(plan.data?.status === "ready" ? id : undefined);
  const ready = plan.data?.status === "ready";
  const leaveBy = useQuery({
    queryKey: ["leave-by", id, plan.data?.version],
    queryFn: () => api.leaveBy(id),
    enabled: ready,
  });
  const prep = useQuery({
    queryKey: ["checklist", id, plan.data?.version],
    queryFn: () => api.checklist(id),
    enabled: ready,
  });
  const [rainNote, setRainNote] = useState<string | null>(null);
  const swaps = useQuery({
    queryKey: ["day-swaps", id, plan.data?.version],
    queryFn: () => api.daySwaps(id),
    enabled: ready,
  });
  const rain = useQuery({
    queryKey: [
      "rain",
      id,
      plan.data?.version,
      media.data?.status === "ready" || media.data?.status === "off",
    ],
    queryFn: () => api.rainPlans(id),
    enabled: ready && Boolean(media.data) && media.data?.status !== "pending",
  });
  const save = useMutation({
    mutationFn: (doc: PlanDoc) =>
      api.patchPlan(id, { doc, base_version: plan.data?.version }),
    onSuccess: (d) => {
      qc.setQueryData(["plan", id], d.plan);
      qc.setQueryData(["rehearsal", d.rehearsal.id], d.rehearsal);
      setEditing(false);
    },
  });
  if (plan.isLoading)
    return (
      <div
        className="mx-auto max-w-3xl space-y-4 px-4 pt-8 sm:px-8"
        aria-busy="true"
        aria-label="Loading the plan"
      >
        <Skeleton className="h-44 rounded-[var(--radius-card)]" />
        <Skeleton className="h-10 w-2/3" />
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-16" />
        ))}
      </div>
    );
  if (plan.isError || !plan.data)
    return (
      <p className="p-8 text-red">
        {(plan.error as Error)?.message ?? "Plan not found."}
      </p>
    );
  const p = plan.data;
  if (p.status === "parsing" || (p.status === "error" && !p.doc))
    return (
      <Progress
        plan={p}
        onDone={() => qc.invalidateQueries({ queryKey: ["plan", id] })}
      />
    );
  if (!p.doc) return null;
  const mine = canEdit(id);
  return (
    <div className="mx-auto max-w-3xl px-4 pb-24 pt-8 sm:px-8">
      <div className="card flex flex-wrap items-start gap-x-8 gap-y-5 p-6 sm:p-8">
        <div className="min-w-0 flex-1 basis-80">
          <h1 className="h-page">{p.doc.title}</h1>
          <p className="mt-4 max-w-xl leading-relaxed text-ink-2">
            {p.summary}
          </p>
          {reh.data && (
            <div className="mt-5 flex flex-wrap items-center gap-2">
              {reh.data.counts.red > 0 && (
                <span className="badge badge-red">
                  <SeverityMark severity="red" className="[&_svg]:size-3.5" />
                  {reh.data.counts.red} will break
                </span>
              )}
              {reh.data.counts.amber > 0 && (
                <span className="badge badge-amber">
                  <SeverityMark severity="amber" className="[&_svg]:size-3.5" />
                  {reh.data.counts.amber} tight
                </span>
              )}
              {reh.data.counts.tip > 0 && (
                <span className="badge badge-tip">
                  <SeverityMark severity="tip" className="[&_svg]:size-3.5" />
                  {reh.data.counts.tip}{" "}
                  {reh.data.counts.tip === 1 ? "tip" : "tips"}
                </span>
              )}
              {!reh.data.counts.red && !reh.data.counts.amber && (
                <span className="badge badge-route">Nothing breaks</span>
              )}
            </div>
          )}
        </div>
        {p.score !== null && (
          <div className="flex w-32 flex-col items-center gap-2 text-center">
            <ScoreStamp score={p.score} size="lg" tilt={3} />
            {reh.data && (
              <div className="w-full">
                <GrowBar
                  value={reh.data.confidence * 100}
                  barClass="bg-route"
                  className="h-1.5"
                />
                <div className="mt-1 text-xs text-ink-3">
                  {Math.round(reh.data.confidence * 100)}% of facts verified
                </div>
              </div>
            )}
          </div>
        )}
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-1.5 print:hidden">
        <Link to={`/p/${id}/rehearsal`} className="btn btn-primary mr-2">
          <Play className="size-4" fill="currentColor" /> Watch the rehearsal
        </Link>
        {mine && (
          <>
            <button
              type="button"
              onClick={() => setEditing((e) => !e)}
              aria-pressed={editing}
              className={clsx(
                "btn btn-ghost",
                editing && "bg-paper-2 text-ink",
              )}
            >
              <Pencil className="size-4" />
              {editing ? "Stop editing" : "Edit times"}
            </button>
            <ShareButton planId={id} icon={<Users className="size-4" />} />
            <Link to={`/p/${id}/live`} className="btn btn-ghost">
              <MapPinned className="size-4" /> Live mode
            </Link>
          </>
        )}
        {reh.data && (
          <button
            type="button"
            onClick={() => downloadIcs(p.doc!, reh.data!)}
            className="btn btn-ghost"
          >
            <CalendarPlus className="size-4" /> Add to calendar
          </button>
        )}
        {reh.data && (
          <button
            type="button"
            onClick={() => setCard(true)}
            className="btn btn-ghost"
          >
            <ImageIcon className="size-4" /> Postcard
          </button>
        )}
        <Link to={`/compare?a=${id}`} className="btn btn-ghost">
          <Columns2 className="size-4" /> Compare
        </Link>
        <button
          type="button"
          onClick={() => window.print()}
          className="btn btn-ghost"
        >
          <Printer className="size-4" /> Print
        </button>
      </div>
      {p.doc.notes.length > 0 && (
        <ul className="alert alert-amber mt-6 space-y-1 text-ink-2">
          {p.doc.notes.map((n, i) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      )}
      {save.isError && (
        <p className="mt-4 text-red">{(save.error as Error).message}</p>
      )}
      <div className="mt-10">
        {editing ? (
          <DayEditor
            doc={p.doc}
            saving={save.isPending}
            onSave={(d) => save.mutate(d)}
          />
        ) : (
          <DayList
            doc={p.doc}
            r={reh.data}
            photos={media.data?.stops}
            leave={
              leaveBy.data?.plan_version === p.version
                ? leaveBy.data.stops
                : undefined
            }
          />
        )}
      </div>
      {mine && <TripReview planId={id} />}
      {prep.data?.plan_version === p.version && (
        <Checklist planId={id} items={prep.data.items} />
      )}
      {Boolean(rainNote || rain.data || swaps.data?.swaps.length) && (
        <RainPlans
          swap={
            swaps.data?.plan_version === p.version ? swaps.data.swaps[0] : null
          }
          plans={rain.data?.plan_version === p.version ? rain.data.plans : []}
          note={rainNote}
          onSwitched={setRainNote}
          doc={p.doc}
          planId={id}
          version={p.version}
          editable={mine}
        />
      )}
      <NearbyPlaces
        planId={id}
        doc={p.doc}
        base={reh.data}
        editable={mine}
        places={media.data?.places ?? []}
        status={media.data?.status}
        credit={media.data?.credit}
      />
      {card && reh.data && (
        <PostcardDialog
          r={reh.data}
          title={p.doc.title}
          onClose={() => setCard(false)}
        />
      )}
    </div>
  );
}
