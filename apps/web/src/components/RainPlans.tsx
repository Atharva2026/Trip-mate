import { useState } from "react";
import clsx from "clsx";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, CloudRain, Umbrella } from "lucide-react";
import { api } from "../lib/api";
import type { PlanDoc, PlanRow, RainPlan } from "../lib/types";
import { fmtDate } from "../lib/format";
import { SeverityMark } from "./Severity";
import { PhotoThumb } from "./Photo";

const COVER: Record<string, string> = {
  cave: "Mostly dry under the rock.",
  museum: "Indoors.",
  temple:
    "Most working temples have a covered hall; ruins don't, so check before you rely on it.",
};

function RainCard({
  rp,
  doc,
  planId,
  version,
  editable,
  onSwitched,
}: {
  rp: RainPlan;
  doc: PlanDoc;
  planId: string;
  version: number;
  editable: boolean;
  onSwitched: (note: string) => void;
}) {
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const day = doc.days.find((d) => d.index === rp.day_index);
  const use = useMutation({
    mutationFn: () =>
      api.patchPlan(planId, { doc: rp.doc, base_version: version }),
    onSuccess: (d) => {
      onSwitched(
        `Switched: Day ${rp.day_index + 1} now has ${rp.alt.name} instead of ${rp.stop_name}.`,
      );
      qc.setQueryData<PlanRow>(["plan", planId], d.plan);
      qc.setQueryData(["rehearsal", d.rehearsal.id], d.rehearsal);
      for (const k of ["places", "leave-by", "checklist", "rain"])
        qc.invalidateQueries({ queryKey: [k, planId] });
    },
    onError: (e: Error) => setError(e.message),
  });
  const kind = (rp.alt.label ?? rp.alt.category).toLowerCase();
  const delta = rp.score_after - rp.score_before;
  return (
    <li
      className={clsx(
        "flex gap-4 rounded-2xl p-4 ring-1",
        rp.forecast ? "bg-[#e6eef6] ring-[#b9cde0]" : "bg-card ring-line",
      )}
    >
      {rp.alt.image && rp.alt.image_page ? (
        <PhotoThumb
          className="size-20 sm:size-24"
          photo={{
            image: rp.alt.image,
            thumb: rp.alt.thumb,
            image_page: rp.alt.image_page,
            title: rp.alt.name,
            description: rp.alt.description,
            wikipedia: rp.alt.wikipedia,
          }}
        />
      ) : (
        <span
          className="grid size-20 shrink-0 place-items-center rounded-xl bg-paper-2 text-ink-3 sm:size-24"
          aria-hidden
        >
          <Umbrella className="size-7" />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 text-sm text-ink-2">
          <span className="font-medium text-ink">Day {rp.day_index + 1}</span>
          {day && <span>{fmtDate(day.date)}</span>}
          {rp.forecast && (
            <span className="inline-flex items-center gap-1 rounded-full bg-[#2f5f8a] px-2 py-0.5 text-xs font-medium text-white">
              <CloudRain className="size-3.5" /> Rain forecast
            </span>
          )}
        </p>
        {rp.forecast && (
          <p className="mt-1 text-sm text-ink-2">{rp.forecast}</p>
        )}
        <p className="mt-1.5">
          Swap <span className="font-medium">{rp.stop_name}</span> for{" "}
          <span className="font-medium">{rp.alt.name}</span>, a {kind}{" "}
          {rp.alt.km < 0.5 ? "close by" : `${rp.alt.km} km away`}.
        </p>
        {COVER[rp.alt.category] && (
          <p className="mt-0.5 text-sm text-ink-3">{COVER[rp.alt.category]}</p>
        )}
        {rp.new_problems.length ? (
          <ul className="mt-2 space-y-0.5 text-sm">
            {rp.new_problems.slice(0, 2).map((p, i) => (
              <li key={i} className="flex items-start gap-1.5 text-ink-2">
                <SeverityMark severity={p.severity} className="mt-0.5" />{" "}
                {p.title}: {p.message}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 flex items-center gap-1.5 text-sm font-medium text-route">
            <Check className="size-4" /> The rest of the day still works
            {delta !== 0 && (
              <span className="font-normal text-ink-2">
                {" "}
                (score {rp.score_before} becomes {rp.score_after})
              </span>
            )}
          </p>
        )}
        {use.isSuccess ? (
          <p className="mt-3 text-sm text-ink-2">
            Switched. Your plan now has {rp.alt.name} on Day {rp.day_index + 1}.
          </p>
        ) : editable ? (
          <button
            type="button"
            onClick={() => use.mutate()}
            disabled={use.isPending}
            className={clsx(
              "mt-3 rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-60",
              rp.forecast
                ? "bg-[#2f5f8a] text-white hover:brightness-110"
                : "ring-1 ring-line hover:bg-paper-2",
            )}
          >
            {use.isPending ? "Switching" : "Use the rain plan"}
          </button>
        ) : null}
        {error && <p className="mt-2 text-sm text-red">{error}</p>}
      </div>
    </li>
  );
}

/** One rehearsed rain plan per day; days with rain in the forecast come first. */
export function RainPlans({
  plans,
  doc,
  planId,
  version,
  editable,
  note,
  onSwitched,
}: {
  plans: RainPlan[];
  doc: PlanDoc;
  planId: string;
  version: number;
  editable: boolean;
  note?: string | null;
  onSwitched: (note: string) => void;
}) {
  if (!plans.length && !note) return null;
  const sorted = [...plans].sort(
    (a, b) =>
      Number(Boolean(b.forecast)) - Number(Boolean(a.forecast)) ||
      a.day_index - b.day_index,
  );
  const wet = plans.some((p) => p.forecast);
  return (
    <section
      aria-labelledby="rain"
      className="mt-16 border-t border-line pt-8 print:hidden"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="rain" className="display text-3xl font-medium">
          If it rains
        </h2>
        <p className="text-sm text-ink-3">
          {wet
            ? "Rain is in the forecast. Each swap has been rehearsed."
            : "No rain forecast now. Each swap has been rehearsed, ready if that changes."}
        </p>
      </div>
      {note && (
        <p
          role="status"
          className="mt-4 flex items-center gap-2 rounded-xl bg-route/10 px-3 py-2 text-sm font-medium text-route"
        >
          <Check className="size-4 shrink-0" /> {note}
        </p>
      )}
      <ul className="mt-6 space-y-3">
        {sorted.map((rp) => (
          <RainCard
            key={rp.day_index}
            rp={rp}
            doc={doc}
            planId={planId}
            version={version}
            editable={editable}
            onSwitched={onSwitched}
          />
        ))}
      </ul>
    </section>
  );
}
