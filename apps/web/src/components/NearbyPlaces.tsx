import { useState } from "react";
import clsx from "clsx";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Loader2, MapPin, Plus } from "lucide-react";
import { addFor, api } from "../lib/api";
import type { NearbyPlace, PlanDoc, PlanRow, Rehearsal } from "../lib/types";
import { fmtDate } from "../lib/format";
import { SeverityMark } from "./Severity";
import { PhotoDialog } from "./Photo";
import { scoreTone } from "./ScoreBreakdown";

type Verdict = {
  r: Rehearsal;
  doc: PlanDoc;
  day: number;
  fresh: { title: string; severity: "red" | "amber" }[];
  moved?: number; // the nearest day, when another day works better
  triedOthers?: boolean; // other days were tried and none had room
};

const fitsIn = (v: Verdict) => v.fresh.length === 0; // tips may still cost a point or two
const reds = (v: Verdict) => v.fresh.filter((f) => f.severity === "red").length;

const key = (b: {
  rule_id: string;
  stop_id: string | null;
  day_index: number;
}) => `${b.rule_id}:${b.stop_id ?? `day${b.day_index}`}`;

function PlaceCard({
  p,
  planId,
  doc,
  base,
  editable,
}: {
  p: NearbyPlace;
  planId: string;
  doc: PlanDoc;
  base: Rehearsal;
  editable: boolean;
}) {
  const qc = useQueryClient();
  const [photo, setPhoto] = useState(false);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [error, setError] = useState<string | null>(null);
  const before = new Set(base.breakpoints.map(key));
  const tryDay = async (dayIndex: number): Promise<Verdict> => {
    const d = await api.whatIf(planId, {
      skip: [],
      shift: {},
      extend: {},
      add: [addFor(p, dayIndex)],
    });
    const fresh = d.rehearsal.breakpoints
      .filter((b) => b.severity !== "tip" && !before.has(key(b)))
      .map((b) => ({ title: b.title, severity: b.severity as "red" | "amber" }))
      .sort((a, b) =>
        a.severity === b.severity ? 0 : a.severity === "red" ? -1 : 1,
      );
    return { r: d.rehearsal, doc: d.doc, day: dayIndex, fresh };
  };
  const test = useMutation({
    // Try the nearest day first; if it doesn't fit there, see whether another day takes it.
    mutationFn: async () => {
      const first = await tryDay(p.near.day_index);
      if (fitsIn(first)) return first;
      const others = doc.days
        .filter((d) => d.index !== p.near.day_index)
        .slice(0, 4);
      const rest = await Promise.all(others.map((d) => tryDay(d.index)));
      const rank = (v: Verdict) => [fitsIn(v) ? 0 : 1, reds(v), -v.r.score];
      const best = [first, ...rest].sort((a, b) => {
        const [x, y] = [rank(a), rank(b)];
        return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
      })[0];
      return best !== first && fitsIn(best)
        ? { ...best, moved: first.day }
        : { ...first, triedOthers: others.length > 0 };
    },
    onSuccess: setVerdict,
    onError: (e: Error) => setError(e.message),
  });
  const day = doc.days.find(
    (d) => d.index === (verdict?.day ?? p.near.day_index),
  );
  const save = useMutation({
    mutationFn: () =>
      api.patchPlan(planId, {
        doc: verdict!.doc,
        base_version: base.plan_version,
      }),
    onSuccess: (d) => {
      qc.setQueryData<PlanRow>(["plan", planId], d.plan);
      qc.setQueryData(["rehearsal", d.rehearsal.id], d.rehearsal);
      qc.invalidateQueries({ queryKey: ["places", planId] });
    },
    onError: (e: Error) => setError(e.message),
  });
  const fits = verdict && fitsIn(verdict);
  return (
    <li className="flex w-[17rem] shrink-0 snap-start flex-col">
      <button
        type="button"
        onClick={() => p.image && setPhoto(true)}
        disabled={!p.image}
        aria-label={p.image ? `Photo of ${p.name}` : undefined}
        className="group relative aspect-[4/3] overflow-hidden rounded-2xl bg-paper-2 ring-1 ring-line"
      >
        {p.image ? (
          <img
            src={p.thumb ?? p.image}
            srcSet={`${p.thumb} 240w, ${p.image} 800w`}
            sizes="17rem"
            alt=""
            loading="lazy"
            className="size-full object-cover transition-transform duration-500 group-hover:scale-105"
          />
        ) : (
          <span className="flex size-full items-end bg-gradient-to-br from-[#b2d6ec] via-[#c4e2f4] to-[#f6c768] p-3 text-left text-sm font-medium text-ink/70">
            {p.label}
          </span>
        )}
        <span className="absolute left-2.5 top-2.5 rounded-full bg-card/90 px-2 py-0.5 text-xs font-medium text-ink-2 backdrop-blur">
          {p.label}
        </span>
      </button>
      <h3 className="display mt-3 text-lg font-medium leading-snug">
        {p.name}
      </h3>
      {p.description && p.description !== p.label && (
        <p className="mt-0.5 line-clamp-2 text-sm text-ink-2 first-letter:uppercase">
          {p.description}
        </p>
      )}
      <p className="mt-1 flex items-center gap-1 text-xs text-ink-3">
        <MapPin className="size-3" />
        {p.near.km < 0.5 ? "Next to" : `${p.near.km} km from`}{" "}
        {p.near.stop_name}, Day {p.near.day_index + 1}
      </p>
      <div className="mt-3" aria-live="polite">
        {!verdict ? (
          <button
            type="button"
            disabled={test.isPending}
            onClick={() => test.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium ring-1 ring-line hover:bg-paper-2 disabled:opacity-60"
          >
            {test.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Plus className="size-4" />
            )}
            {test.isPending
              ? "Rehearsing"
              : `Will it fit on Day ${p.near.day_index + 1}?`}
          </button>
        ) : (
          <div
            className={clsx(
              "rounded-xl p-3 text-sm",
              fits
                ? "bg-route/10"
                : verdict.fresh.some((f) => f.severity === "red")
                  ? "bg-red-wash"
                  : "bg-amber-wash",
            )}
          >
            {verdict.moved !== undefined && (
              <p className="mb-1.5 text-ink-2">
                Day {verdict.moved + 1} is too full for it.
              </p>
            )}
            {fits ? (
              <p className="flex items-start gap-1.5 font-medium text-route">
                <Check className="mt-0.5 size-4 shrink-0" />
                <span>
                  {verdict.moved !== undefined
                    ? `It fits on Day ${verdict.day + 1}${day ? `, ${fmtDate(day.date)}` : ""}, with nothing new going wrong.`
                    : `It fits. Day ${verdict.day + 1}${day ? `, ${fmtDate(day.date)},` : ""} still works.`}
                  {verdict.r.score !== base.score && (
                    <span className="mt-0.5 block font-normal text-ink-2">
                      Score {base.score} becomes {verdict.r.score}, from tips
                      only.
                    </span>
                  )}
                </span>
              </p>
            ) : (
              <>
                <p className="font-medium">
                  Score{" "}
                  <span className={clsx("tabular", scoreTone(base.score))}>
                    {base.score}
                  </span>{" "}
                  becomes{" "}
                  <span className={clsx("tabular", scoreTone(verdict.r.score))}>
                    {verdict.r.score}
                  </span>
                </p>
                <ul className="mt-1 space-y-0.5">
                  {verdict.fresh.slice(0, 2).map((f, i) => (
                    <li key={i} className="flex items-start gap-1.5 text-ink-2">
                      <SeverityMark severity={f.severity} className="mt-0.5" />
                      {f.title}
                    </li>
                  ))}
                  {verdict.fresh.length > 2 && (
                    <li className="pl-5 text-ink-3">
                      and {verdict.fresh.length - 2} more
                    </li>
                  )}
                </ul>
                {verdict.triedOthers && (
                  <p className="mt-1.5 text-ink-2">
                    No other day has room for it either.
                  </p>
                )}
              </>
            )}
            {save.isSuccess ? (
              <p className="mt-2 text-ink-2">Added to Day {verdict.day + 1}.</p>
            ) : editable ? (
              <button
                type="button"
                disabled={save.isPending}
                onClick={() => save.mutate()}
                className={clsx(
                  "mt-2.5 w-full rounded-lg py-1.5 text-sm font-medium disabled:opacity-60",
                  fits
                    ? "bg-route text-white hover:brightness-110"
                    : "bg-card ring-1 ring-line hover:bg-paper-2",
                )}
              >
                {save.isPending
                  ? "Adding"
                  : fits
                    ? `Add to Day ${verdict.day + 1}`
                    : "Add it anyway"}
              </button>
            ) : null}
          </div>
        )}
        {error && <p className="mt-2 text-sm text-red">{error}</p>}
      </div>
      {photo && p.image && (
        <PhotoDialog
          photo={{
            image: p.image,
            image_page: p.image_page!,
            title: p.name,
            description: p.description !== p.label ? p.description : null,
            wikipedia: p.wikipedia,
          }}
          onClose={() => setPhoto(false)}
        />
      )}
    </li>
  );
}

export function NearbyPlaces({
  planId,
  doc,
  base,
  editable,
  places,
  status,
  credit,
}: {
  planId: string;
  doc: PlanDoc;
  base?: Rehearsal;
  editable: boolean;
  places: NearbyPlace[];
  status?: string;
  credit?: string;
}) {
  if (status === "off" || (!places.length && status === "ready") || !base)
    return null;
  return (
    <section
      aria-labelledby="nearby"
      className="mt-16 border-t border-line pt-8 print:hidden"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="nearby" className="display text-3xl font-medium">
          Worth seeing nearby
        </h2>
        <p className="text-sm text-ink-3">
          Ranked by how well known they are. Test one before you add it.
        </p>
      </div>
      {status === "pending" && !places.length ? (
        <p className="mt-6 flex items-center gap-2 text-ink-3">
          <Loader2 className="size-4 animate-spin" /> Looking up photos and
          places around your stops
        </p>
      ) : (
        <ul className="-mx-4 mt-6 flex snap-x snap-mandatory scroll-px-4 gap-5 overflow-x-auto px-4 pb-4 sm:-mx-8 sm:scroll-px-8 sm:px-8">
          {places.map((p) => (
            <PlaceCard
              key={p.id}
              p={p}
              planId={planId}
              doc={doc}
              base={base}
              editable={editable}
            />
          ))}
        </ul>
      )}
      {credit && (
        <p className="mt-2 text-xs text-ink-3">
          {credit} Open a photo for its author and licence.
        </p>
      )}
    </section>
  );
}
