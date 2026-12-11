import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpDown, Map as MapIcon, Play } from "lucide-react";
import clsx from "clsx";
import { api, editTokens } from "../lib/api";
import { fmtDate } from "../lib/format";
import { ScoreStamp } from "../components/Severity";
import { Reveal, Skeleton } from "../components/ui";

type Band = "all" | "breaks" | "tight" | "works";
type Order = "recent" | "soonest" | "worst" | "best" | "name";

const BANDS: [Band, string][] = [
  ["all", "All"],
  ["breaks", "Will break"],
  ["tight", "Tight"],
  ["works", "Works"],
];
const ORDERS: [Order, string][] = [
  ["recent", "Recently changed"],
  ["soonest", "Trip date"],
  ["worst", "Lowest score first"],
  ["best", "Highest score first"],
  ["name", "Name"],
];
// The same bands the score is coloured by: under 50 something breaks, 85 and up it works.
const band = (score: number | null): Band =>
  score === null
    ? "all"
    : score < 50
      ? "breaks"
      : score < 85
        ? "tight"
        : "works";

export function Trips() {
  const ids = Object.keys(editTokens());
  const q = useQuery({
    queryKey: ["trips", ids.join(",")],
    queryFn: () => api.plans(ids),
  });
  const [show, setShow] = useState<Band>("all");
  const [order, setOrder] = useState<Order>("recent");
  const trips = useMemo(() => {
    const score = (p: NonNullable<typeof q.data>[number]) =>
      p.latest_rehearsal?.score ?? null;
    const list = (q.data ?? []).filter(
      (p) => show === "all" || band(score(p)) === show,
    );
    return [...list].sort((a, b) => {
      if (order === "name") return a.title.localeCompare(b.title);
      if (order === "recent")
        return (b.updated_at ?? "").localeCompare(a.updated_at ?? "");
      if (order === "soonest")
        return (a.start_date ?? "9999").localeCompare(b.start_date ?? "9999");
      const sa = score(a) ?? (order === "worst" ? 101 : -1);
      const sb = score(b) ?? (order === "worst" ? 101 : -1);
      return order === "worst" ? sa - sb : sb - sa;
    });
  }, [q.data, show, order]);
  const total = q.data?.length ?? 0;
  return (
    <div className="mx-auto max-w-3xl px-4 pb-24 pt-8 sm:px-8">
      <h1 className="h-page">My trips</h1>
      <p className="lede mt-2">
        Plans made on this device, and plans saved to your account.
      </p>

      {total > 1 && (
        <div className="mt-8 flex flex-wrap items-center justify-between gap-3">
          <div className="seg" role="group" aria-label="Show">
            {BANDS.map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={show === id}
                onClick={() => setShow(id)}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="inline-flex items-center gap-2 text-sm text-ink-2">
            <ArrowUpDown className="size-4" aria-hidden />
            <span className="sr-only">Sort by</span>
            <select
              value={order}
              onChange={(e) => setOrder(e.target.value as Order)}
              className="field w-auto py-1.5 pr-8 text-sm"
            >
              {ORDERS.map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      <ul className={clsx("space-y-3", total > 1 ? "mt-5" : "mt-8")}>
        {q.isLoading &&
          [0, 1, 2].map((i) => (
            <li key={i}>
              <Skeleton className="h-[5.5rem] rounded-[var(--radius-card)]" />
            </li>
          ))}
        {trips.map((p, i) => (
          <Reveal as="li" key={p.id} delay={Math.min(i, 6) * 50}>
            <Link
              to={`/p/${p.id}`}
              className="card card-hover group flex items-center gap-5 p-3 pr-4 sm:pr-5"
            >
              {p.latest_rehearsal ? (
                <span className="transition-transform duration-300 ease-[var(--ease-spring)] group-hover:-rotate-3">
                  <ScoreStamp
                    score={p.latest_rehearsal.score}
                    size="sm"
                    label={null}
                    tilt={i % 2 ? 3 : -3}
                  />
                </span>
              ) : (
                <span
                  className="grid h-14 w-12 place-items-center rounded-lg border-2 border-dashed border-line text-ink-3"
                  aria-label="Not rehearsed yet"
                >
                  –
                </span>
              )}
              <span className="min-w-0 flex-1 border-l-2 border-dashed border-line pl-5">
                <span className="display block truncate text-xl font-semibold group-hover:text-route">
                  {p.title}
                </span>
                <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-2">
                  <span>{p.destination || "Somewhere"}</span>
                  {p.start_date && (
                    <span className="text-ink-3">
                      from {fmtDate(p.start_date)}
                    </span>
                  )}
                  {p.status === "error" && (
                    <span className="badge badge-red">Couldn't be read</span>
                  )}
                  {p.status === "parsing" && (
                    <span className="badge badge-quiet">Still reading</span>
                  )}
                </span>
              </span>
              <span className="hidden items-center gap-1.5 rounded-full bg-paper px-3 py-1.5 text-sm font-semibold text-ink-2 transition-colors group-hover:bg-marigold group-hover:text-ink sm:inline-flex">
                <Play className="size-3.5" fill="currentColor" /> Open
              </span>
            </Link>
          </Reveal>
        ))}
        {q.data && total > 0 && !trips.length && (
          <li className="rounded-[var(--radius-card)] border-2 border-dashed border-line p-6 text-ink-2">
            No trips in this group.{" "}
            <button
              type="button"
              onClick={() => setShow("all")}
              className="font-medium text-route underline underline-offset-2"
            >
              Show all {total}
            </button>
          </li>
        )}
        {q.data && !total && (
          <li className="card flex flex-col items-center px-6 py-12 text-center">
            <span className="grid size-14 place-items-center rounded-full bg-route-wash text-route">
              <MapIcon className="size-6" />
            </span>
            <h2 className="h-card mt-4">No trips yet</h2>
            <p className="mt-1 max-w-sm text-ink-2">
              Paste a plan from a chatbot, or describe the trip in a line, and
              it will show up here.
            </p>
            <Link to="/#yours" className="btn btn-primary mt-5">
              <Play className="size-4" fill="currentColor" /> Rehearse your
              first trip
            </Link>
          </li>
        )}
        {q.isError && (
          <li className="alert alert-red">
            Couldn't load your trips: {(q.error as Error).message}
          </li>
        )}
      </ul>
    </div>
  );
}
