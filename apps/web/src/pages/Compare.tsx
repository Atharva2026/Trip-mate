import { useState } from "react";
import clsx from "clsx";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { api, editTokens, rememberPlan } from "../lib/api";
import type { CompareSide } from "../lib/types";
import { fmtDate } from "../lib/format";
import { SeverityMark } from "../components/Severity";

const scoreTone = (s: number) =>
  s >= 85 ? "text-route" : s >= 50 ? "text-amber" : "text-red";

function Picker({
  exclude,
  onPick,
  against,
}: {
  exclude: string[];
  onPick: (id: string) => void;
  against?: string;
}) {
  const other = useQuery({
    queryKey: ["plan", against],
    queryFn: () => api.plan(against!),
    enabled: Boolean(against),
  });
  const ids = Object.keys(editTokens()).filter((i) => !exclude.includes(i));
  const trips = useQuery({
    queryKey: ["trips", ids.join(",")],
    queryFn: () => api.plans(ids),
    enabled: ids.length > 0,
  });
  const [text, setText] = useState("");
  const create = useMutation({
    mutationFn: () => api.createPlan({ type: "text", text }),
    onSuccess: (d) => {
      rememberPlan(d.id, d.edit_token);
      onPick(d.id);
    },
  });
  const ready = trips.data?.filter((t) => t.status === "ready") ?? [];
  return (
    <>
      {other.data && (
        <p className="mt-6 text-ink-2">
          Plan A is{" "}
          <span className="font-medium text-ink">{other.data.title}</span>. Now
          choose plan B.
        </p>
      )}
      <div className="mt-8 grid gap-10 md:grid-cols-2">
        <div>
          <h2 className="font-medium">Paste the other plan</h2>
          <p className="mt-1 text-sm text-ink-2">
            Another chatbot's answer for the same trip works best.
          </p>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={9}
            aria-label="The other plan"
            placeholder="Day 1: Reach Gokarna by 6 am, breakfast, Kudle Beach…"
            className="mt-3 w-full rounded-2xl bg-card p-4 ring-1 ring-line focus:outline-none focus:ring-2 focus:ring-route"
          />
          <button
            type="button"
            onClick={() => create.mutate()}
            disabled={text.trim().length < 20 || create.isPending}
            className="mt-3 rounded-full bg-marigold px-4 py-2.5 font-semibold text-ink hover:bg-marigold-2 disabled:opacity-50"
          >
            {create.isPending ? "Reading it" : "Rehearse and compare"}
          </button>
          {create.error && (
            <p className="mt-2 text-sm text-red">
              {(create.error as Error).message}
            </p>
          )}
        </div>
        <div>
          <h2 className="font-medium">Or pick one of your trips</h2>
          {ready.length ? (
            <ul className="mt-3 divide-y divide-line border-y border-line">
              {ready.map((t) => (
                <li key={t.id}>
                  <button
                    type="button"
                    onClick={() => onPick(t.id)}
                    className="flex w-full items-center gap-4 py-3 text-left hover:bg-card/70"
                  >
                    <span
                      className={clsx(
                        "display w-10 text-right text-2xl font-medium tabular-nums",
                        t.latest_rehearsal
                          ? scoreTone(t.latest_rehearsal.score)
                          : "text-ink-3",
                      )}
                    >
                      {t.latest_rehearsal?.score ?? "–"}
                    </span>
                    <span className="min-w-0">
                      <span className="block font-medium">{t.title}</span>
                      <span className="text-sm text-ink-2">
                        {t.destination || "Somewhere"}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-ink-2">
              No other trips on this device yet.
            </p>
          )}
        </div>
      </div>
    </>
  );
}

function Head({ side, label }: { side: CompareSide; label: string }) {
  return (
    <div>
      <p className="text-sm text-ink-3">{label}</p>
      <Link
        to={`/p/${side.id}`}
        className="mt-0.5 block font-medium leading-snug hover:text-route"
      >
        {side.title}
      </Link>
      <p
        className={clsx(
          "display mt-2 text-6xl font-medium tabular-nums",
          scoreTone(side.score),
        )}
      >
        {side.score}
      </p>
      <p className="text-sm text-ink-2">
        {side.red ? `${side.red} will break` : "Nothing breaks"}
        {side.amber ? `, ${side.amber} tight` : ""}
      </p>
    </div>
  );
}

function DayCell({ d }: { d?: CompareSide["days"][number] }) {
  if (!d) return <p className="text-sm text-ink-3">No day</p>;
  return (
    <div className="text-sm">
      <p>
        {d.stops.length} stops, {d.awake_h} h on your feet
        {d.walk_km >= 1 ? `, ${d.walk_km} km walking` : ""}
      </p>
      <p className="mt-1 flex flex-wrap gap-x-3 text-ink-2">
        {d.red > 0 && (
          <span className="inline-flex items-center gap-1">
            <SeverityMark severity="red" />{" "}
            {d.red === 1 ? "1 break" : `${d.red} breaks`}
          </span>
        )}
        {d.amber > 0 && (
          <span className="inline-flex items-center gap-1">
            <SeverityMark severity="amber" /> {d.amber} tight
          </span>
        )}
        {!d.red && !d.amber && <span className="text-route">Works</span>}
      </p>
    </div>
  );
}

function Problems({ side }: { side: CompareSide }) {
  if (!side.problems.length)
    return <p className="text-sm text-route">Nothing breaks or runs tight.</p>;
  return (
    <ul className="space-y-2 text-sm">
      {side.problems.slice(0, 6).map((p, i) => (
        <li key={i} className="flex items-start gap-2">
          <SeverityMark severity={p.severity} className="mt-0.5" />
          <span>
            <span className="font-medium">{p.title}</span>
            {p.stop_name ? ` at ${p.stop_name}` : ""}
            <span className="text-ink-3">, Day {p.day_index + 1}</span>
          </span>
        </li>
      ))}
      {side.problems.length > 6 && (
        <li className="text-ink-3">and {side.problems.length - 6} more</li>
      )}
    </ul>
  );
}

/** Two plans for the same trip, rehearsed side by side. */
export function Compare() {
  const [params, setParams] = useSearchParams();
  const a = params.get("a") ?? "";
  const b = params.get("b") ?? "";
  const pick = (k: "a" | "b") => (id: string) =>
    setParams((p) => (p.set(k, id), p));
  const q = useQuery({
    queryKey: ["compare", a, b],
    queryFn: () => api.compare(a, b),
    enabled: Boolean(a && b),
    refetchInterval: (query) =>
      query.state.data && !query.state.data.ready ? 1500 : false,
  });
  const c = q.data;
  return (
    <div className="mx-auto max-w-5xl px-4 pb-24 pt-8 sm:px-8">
      <h1 className="display text-5xl font-medium">Compare two plans</h1>
      <p className="mt-2 max-w-2xl text-ink-2">
        Both are rehearsed the same way, against the same roads, hours, sun and
        weather.
      </p>
      {!a || !b ? (
        <Picker
          exclude={[a, b].filter(Boolean)}
          onPick={pick(a ? "b" : "a")}
          against={a || undefined}
        />
      ) : q.isError ? (
        <p className="mt-8 text-red">{(q.error as Error).message}</p>
      ) : !c || !c.ready ? (
        <p className="mt-10 flex items-center gap-2 text-ink-2" role="status">
          <Loader2 className="size-4 animate-spin" /> Rehearsing both plans
        </p>
      ) : (
        <>
          <div className="mt-10 max-w-3xl" aria-live="polite">
            <p className="display text-3xl font-medium leading-tight">
              {c.verdict[0]}
            </p>
            <ul className="mt-3 space-y-1 text-ink-2">
              {c.verdict.slice(1).map((v, i) => (
                <li key={i}>{v}</li>
              ))}
            </ul>
          </div>
          <div className="mt-10 grid grid-cols-2 gap-x-6 gap-y-8 border-t border-line pt-8 sm:gap-x-12">
            <Head side={c.a} label="Plan A" />
            <Head side={c.b} label="Plan B" />
          </div>
          <h2 className="display mt-12 text-2xl font-medium">Day by day</h2>
          <div className="mt-3 divide-y divide-line border-y border-line">
            {Array.from(
              { length: Math.max(c.a.days.length, c.b.days.length) },
              (_, i) => (
                <div key={i} className="py-4">
                  <p className="text-sm font-medium">
                    Day {i + 1}
                    <span className="ml-2 font-normal text-ink-3">
                      {fmtDate((c.a.days[i] ?? c.b.days[i]).date)}
                    </span>
                  </p>
                  <div className="mt-2 grid grid-cols-2 gap-x-6 sm:gap-x-12">
                    <DayCell d={c.a.days[i]} />
                    <DayCell d={c.b.days[i]} />
                  </div>
                </div>
              ),
            )}
          </div>
          <h2 className="display mt-12 text-2xl font-medium">
            What goes wrong
          </h2>
          <div className="mt-4 grid gap-8 sm:grid-cols-2 sm:gap-x-12">
            <div>
              <p className="mb-2 text-sm text-ink-3">Plan A</p>
              <Problems side={c.a} />
            </div>
            <div>
              <p className="mb-2 text-sm text-ink-3">Plan B</p>
              <Problems side={c.b} />
            </div>
          </div>
          <h2 className="display mt-12 text-2xl font-medium">Places</h2>
          <dl className="mt-4 grid gap-6 text-sm sm:grid-cols-3">
            {(
              [
                ["In both", c.shared],
                ["Only in plan A", c.only_a],
                ["Only in plan B", c.only_b],
              ] as const
            ).map(([t, list]) => (
              <div key={t}>
                <dt className="text-ink-3">{t}</dt>
                <dd className="mt-1">
                  {list.length ? list.join(", ") : "None"}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-12 text-sm text-ink-2">
            <button
              type="button"
              onClick={() => setParams({ a })}
              className="underline underline-offset-2 hover:text-ink"
            >
              Compare plan A with a different plan
            </button>
          </p>
        </>
      )}
    </div>
  );
}
