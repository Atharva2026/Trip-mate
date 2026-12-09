import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Loader2, MapPinned, Play, Users } from "lucide-react";
import clsx from "clsx";
import { api, canEdit } from "../lib/api";
import type { PlanDoc, PlanRow, StepEvent } from "../lib/types";
import { fmtDate, fmtHHMM, inr } from "../lib/format";
import { ScoreDial } from "../components/Severity";
import { ShareButton } from "./Squad";

function Progress({ plan, onDone }: { plan: PlanRow; onDone: () => void }) {
  const [steps, setSteps] = useState<[string, string][]>([]);
  const [state, setState] = useState<Record<string, { status: string; detail?: string | null }>>({});
  const [sub, setSub] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const es = new EventSource(`/api/plans/${plan.id}/stream`);
    es.onmessage = (m) => {
      const ev: StepEvent = JSON.parse(m.data);
      if (ev.type === "hello" && ev.steps) setSteps(ev.steps);
      if (ev.type === "step" && ev.step) setState((s) => ({ ...s, [ev.step!]: { status: ev.status!, detail: ev.detail } }));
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
      <h1 className="display text-3xl font-semibold">Reading your plan</h1>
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
                  done ? "bg-route text-white" : active ? "bg-ink text-white" : "bg-paper-2 text-ink-3",
                )}
              >
                {done ? <Check className="size-4" /> : active ? <Loader2 className="size-4 animate-spin" /> : i + 1}
              </span>
              <div>
                <div className={clsx(!s && "text-ink-3")}>{label}</div>
                {(s?.detail || (active && sub)) && <div className="text-sm text-ink-2">{s?.detail ?? sub}</div>}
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

function DayEditor({ doc, onSave, saving }: { doc: PlanDoc; onSave: (d: PlanDoc) => void; saving: boolean }) {
  const [draft, setDraft] = useState<PlanDoc>(doc);
  const set = (di: number, si: number, patch: Record<string, unknown>) =>
    setDraft((d) => ({ ...d, days: d.days.map((day, i) => (i !== di ? day : { ...day, stops: day.stops.map((s, j) => (j === si ? { ...s, ...patch } : s)) })) }));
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
            setDraft((d) => ({ ...d, start_date: e.target.value, days: d.days.map((day, i) => ({ ...day, date: new Date(+start + i * 86400000).toISOString().slice(0, 10) })) }));
          }}
          className="rounded-md border border-line bg-white px-2 py-1"
        />
      </label>
      <DayList doc={draft} edit={{ set }} />
      <div className="sticky bottom-0 mt-6 flex gap-3 bg-paper/95 py-3 backdrop-blur">
        <button type="submit" disabled={saving} className="rounded-lg bg-ink px-4 py-2 font-medium text-white disabled:opacity-60">
          {saving ? "Saving and rehearsing" : "Save and rehearse again"}
        </button>
      </div>
    </form>
  );
}

function DayList({ doc, edit }: { doc: PlanDoc; edit?: { set: (di: number, si: number, patch: Record<string, unknown>) => void } }) {
  return (
    <div className="space-y-10">
      {doc.days.map((d, di) => (
        <section key={d.index} aria-labelledby={`day-${d.index}`}>
          <h2 id={`day-${d.index}`} className="display text-xl font-semibold">
            Day {d.index + 1} <span className="font-normal text-ink-2">{fmtDate(d.date)}</span>
          </h2>
          {d.note && <p className="text-sm text-ink-2">Staying at {d.note}</p>}
          <ol className="mt-3 border-l-2 border-route/30">
            {d.stops.map((s, si) => (
              <li key={s.id} className="relative py-2.5 pl-5">
                <span aria-hidden className="absolute -left-[5px] top-4 size-2 rounded-full bg-route" />
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  {edit ? (
                    <input
                      type="time"
                      aria-label={`Start time for ${s.name}`}
                      value={s.planned_start ?? ""}
                      onChange={(e) => edit.set(di, si, { planned_start: e.target.value || null })}
                      className="tabular w-28 rounded-md border border-line bg-white px-1.5 py-0.5 text-sm"
                    />
                  ) : (
                    <span className="tabular w-16 text-sm text-ink-2">{fmtHHMM(s.planned_start)}</span>
                  )}
                  <span className="font-medium">{s.name}</span>
                  {edit ? (
                    <label className="text-sm text-ink-2">
                      <input
                        type="number"
                        min={0}
                        max={720}
                        step={5}
                        value={s.duration_min}
                        onChange={(e) => edit.set(di, si, { duration_min: Number(e.target.value) })}
                        className="tabular w-16 rounded-md border border-line bg-white px-1.5 py-0.5"
                      />{" "}
                      min
                    </label>
                  ) : (
                    <span className="text-sm text-ink-3">
                      {s.duration_min} min{s.cost_pp ? `, ${inr(s.cost_pp)}` : ""}
                      {!s.place.resolved && ", location not found"}
                    </span>
                  )}
                </div>
                {s.source_ref && !edit && <p className="mt-0.5 text-sm italic text-ink-3">“{s.source_ref}”</p>}
              </li>
            ))}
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
  const plan = useQuery({ queryKey: ["plan", id], queryFn: () => api.plan(id), refetchInterval: (q) => (q.state.data?.status === "parsing" ? 4000 : false) });
  const save = useMutation({
    mutationFn: (doc: PlanDoc) => api.patchPlan(id, { doc, base_version: plan.data?.version }),
    onSuccess: (d) => {
      qc.setQueryData(["plan", id], d.plan);
      qc.setQueryData(["rehearsal", d.rehearsal.id], d.rehearsal);
      setEditing(false);
    },
  });
  if (plan.isLoading) return <p className="p-8 text-ink-3">Loading</p>;
  if (plan.isError || !plan.data) return <p className="p-8 text-red">{(plan.error as Error)?.message ?? "Plan not found."}</p>;
  const p = plan.data;
  if (p.status === "parsing" || (p.status === "error" && !p.doc)) return <Progress plan={p} onDone={() => qc.invalidateQueries({ queryKey: ["plan", id] })} />;
  if (!p.doc) return null;
  const mine = canEdit(id);
  return (
    <div className="mx-auto max-w-3xl px-4 pb-24 pt-6 sm:px-8">
      <div className="flex flex-wrap items-start gap-6">
        <div className="min-w-0 flex-1">
          <h1 className="display text-3xl font-semibold sm:text-4xl">{p.doc.title}</h1>
          <p className="mt-2 leading-relaxed text-ink-2">{p.summary}</p>
        </div>
        {p.score !== null && (
          <div className="text-right">
            <ScoreDial score={p.score} size="lg" />
            <div className="text-sm text-ink-2">Reality Score</div>
          </div>
        )}
      </div>
      <div className="mt-6 flex flex-wrap gap-2">
        <Link to={`/p/${id}/rehearsal`} className="inline-flex items-center gap-2 rounded-xl bg-ink px-4 py-2.5 font-medium text-white hover:bg-ink-2">
          <Play className="size-4" fill="currentColor" /> Watch the rehearsal
        </Link>
        {mine && (
          <>
            <button type="button" onClick={() => setEditing((e) => !e)} className="rounded-xl px-4 py-2.5 text-ink-2 hover:bg-paper-2">
              {editing ? "Stop editing" : "Edit times"}
            </button>
            <ShareButton planId={id} icon={<Users className="size-4" />} />
            <Link to={`/p/${id}/live`} className="inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-ink-2 hover:bg-paper-2">
              <MapPinned className="size-4" /> Live mode
            </Link>
          </>
        )}
      </div>
      {p.doc.notes.length > 0 && (
        <ul className="mt-6 space-y-1 border-l-2 border-amber/50 pl-4 text-sm text-ink-2">
          {p.doc.notes.map((n, i) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      )}
      {save.isError && <p className="mt-4 text-red">{(save.error as Error).message}</p>}
      <div className="mt-10">{editing ? <DayEditor doc={p.doc} saving={save.isPending} onSave={(d) => save.mutate(d)} /> : <DayList doc={p.doc} />}</div>
    </div>
  );
}
