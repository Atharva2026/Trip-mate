import { useState } from "react";
import clsx from "clsx";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { api } from "../lib/api";
import type { LearnedFactor, TripReview as Review } from "../lib/types";
import { fmtClock, fmtMinutes } from "../lib/format";

const BUCKET: Record<string, string> = {
  local: "Local roads",
  city: "City roads",
  highway: "Highways",
  village: "Village roads",
  ghat: "Ghat roads",
  hill: "Hill roads",
  walk: "Walking",
};

function Delta({ min }: { min: number | null }) {
  if (min === null) return <span className="text-ink-3">–</span>;
  const abs = Math.abs(min);
  return (
    <span
      className={clsx(
        "tabular",
        abs < 10 ? "text-route" : abs < 30 ? "text-amber" : "text-red",
      )}
    >
      {abs < 5 ? "on time" : `${fmtMinutes(abs)} ${min > 0 ? "late" : "early"}`}
    </span>
  );
}

const avg = (xs: number[]) =>
  xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0;

/** After the trip: what was planned, what we rehearsed, and what really happened (from Live mode check-ins). */
export function TripReview({ planId }: { planId: string }) {
  const qc = useQueryClient();
  const [learned, setLearned] = useState<Record<string, LearnedFactor> | null>(
    null,
  );
  const q = useQuery({
    queryKey: ["review", planId],
    queryFn: () => api.review(planId),
    retry: false,
  });
  const share = useMutation({
    mutationFn: (on: boolean) => (on ? api.learn(planId) : api.unlearn(planId)),
    onSuccess: (d) => {
      setLearned(d.learned);
      qc.setQueryData<Review>(["review", planId], (r) =>
        r ? { ...r, shared: d.shared, learned: d.learned } : r,
      );
      for (const k of ["leave-by", "day-swaps", "rain"])
        qc.invalidateQueries({ queryKey: [k, planId] });
    },
  });
  const r = q.data;
  if (!r || !r.stops.length) return null;
  const vsPlan = r.stops.flatMap((s) =>
    s.vs_plan_min === null ? [] : [Math.abs(s.vs_plan_min)],
  );
  const vsReh = r.stops.map((s) => Math.abs(s.vs_rehearsal_min));
  const factors = learned ?? r.learned;
  return (
    <section
      aria-labelledby="review"
      className="mt-16 border-t border-line pt-8"
    >
      <h2 id="review" className="display text-3xl font-medium">
        How it really went
      </h2>
      <p className="mt-2 max-w-2xl text-ink-2">
        From your {r.checkins} Live mode check-in{r.checkins === 1 ? "" : "s"}.
        {vsPlan.length > 0 && (
          <>
            {" "}
            You were {fmtMinutes(avg(vsPlan))} off the original plan on average,
            and {fmtMinutes(avg(vsReh))} off the rehearsal.
          </>
        )}
      </p>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-[34rem] text-left text-sm">
          <thead className="text-ink-3">
            <tr className="border-b border-line">
              <th className="py-2 pr-4 font-normal">Stop</th>
              <th className="py-2 pr-4 font-normal">You got there</th>
              <th className="py-2 pr-4 font-normal">Against the plan</th>
              <th className="py-2 font-normal">Against the rehearsal</th>
            </tr>
          </thead>
          <tbody>
            {r.stops.map((s) => (
              <tr key={s.stop_id} className="border-b border-line/60">
                <td className="py-2.5 pr-4">
                  <span className="font-medium">{s.name}</span>
                  <span className="ml-2 text-ink-3">Day {s.day_index + 1}</span>
                </td>
                <td className="tabular py-2.5 pr-4">{fmtClock(s.actual)}</td>
                <td className="py-2.5 pr-4">
                  <Delta min={s.vs_plan_min} />
                </td>
                <td className="py-2.5">
                  <Delta min={s.vs_rehearsal_min} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {r.legs.length > 0 && (
        <div className="mt-8 rounded-2xl bg-card p-5 ring-1 ring-line">
          <h3 className="font-medium">Travel times we measured</h3>
          <ul className="mt-2 space-y-1 text-sm text-ink-2">
            {r.legs.map((l, i) => (
              <li key={i}>
                {l.from} to {l.to}: {fmtMinutes(l.actual_min)} by{" "}
                {l.mode === "bike" ? "scooter" : l.mode}, rehearsed as{" "}
                {fmtMinutes(l.rehearsed_min)}.
              </li>
            ))}
          </ul>
          <p className="mt-4 max-w-2xl text-sm text-ink-2">
            Sharing these makes future rehearsals more accurate for everyone.
            Only the road type and the minutes are shared, never where you were
            or when.
          </p>
          {r.shared > 0 ? (
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
              <p className="flex items-center gap-1.5 text-sm font-medium text-route">
                <Check className="size-4" /> Shared {r.shared} travel time
                {r.shared === 1 ? "" : "s"}
              </p>
              <button
                type="button"
                onClick={() => share.mutate(false)}
                disabled={share.isPending}
                className="text-sm text-ink-2 underline underline-offset-2 hover:text-ink"
              >
                Stop sharing
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => share.mutate(true)}
              disabled={share.isPending}
              className="mt-3 rounded-full bg-ink px-3 py-1.5 text-sm font-medium text-white hover:bg-ink-2 disabled:opacity-60"
            >
              {share.isPending ? "Sharing" : "Share travel times"}
            </button>
          )}
          {share.error && (
            <p className="mt-2 text-sm text-red">
              {(share.error as Error).message}
            </p>
          )}
          {Object.keys(factors).length > 0 && (
            <p className="mt-4 text-sm text-ink-3">
              What real trips have taught the rehearsal so far:{" "}
              {Object.entries(factors)
                .map(
                  ([k, f]) =>
                    `${BUCKET[k] ?? k} take ${f.factor}× the map's time (${f.trips} trip${f.trips === 1 ? "" : "s"})`,
                )
                .join("; ")}
              .
            </p>
          )}
          {r.shared > 0 && Object.keys(factors).length === 0 && (
            <p className="mt-4 text-sm text-ink-3">
              Rehearsals start using real times once a kind of road has at least
              three of them.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
