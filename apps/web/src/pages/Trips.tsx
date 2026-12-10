import clsx from "clsx";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, editTokens } from "../lib/api";
import { fmtDate } from "../lib/format";

export function Trips() {
  const ids = Object.keys(editTokens());
  const q = useQuery({ queryKey: ["trips", ids.join(",")], queryFn: () => api.plans(ids) });
  return (
    <div className="mx-auto max-w-3xl px-4 pb-20 pt-8 sm:px-8">
      <h1 className="display text-5xl font-medium">My trips</h1>
      <p className="mt-1 text-ink-2">Plans made on this device, and plans saved to your account.</p>
      <ul className="mt-8 divide-y divide-line border-y border-line">
        {q.data?.map((p) => (
          <li key={p.id}>
            <Link to={`/p/${p.id}`} className="group flex items-center gap-4 py-4 transition-colors hover:bg-card/70">
              <span
                className={clsx(
                  "display w-12 shrink-0 text-right text-3xl font-medium tabular-nums",
                  !p.latest_rehearsal ? "text-ink-3" : p.latest_rehearsal.score >= 85 ? "text-route" : p.latest_rehearsal.score >= 50 ? "text-amber" : "text-red",
                )}
                aria-label={p.latest_rehearsal ? `Reality Score ${p.latest_rehearsal.score}` : "Not rehearsed yet"}
              >
                {p.latest_rehearsal ? p.latest_rehearsal.score : "–"}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium group-hover:text-route">{p.title}</span>
                <span className="text-sm text-ink-2">
                  {p.destination || "Somewhere"}
                  {"start_date" in p && (p as { start_date?: string }).start_date ? `, from ${fmtDate((p as { start_date: string }).start_date)}` : ""}
                  {p.status === "error" ? ", couldn't be read" : p.status === "parsing" ? ", still reading" : ""}
                </span>
              </span>
            </Link>
          </li>
        ))}
        {q.data && !q.data.length && (
          <li className="py-6 text-ink-2">
            No trips yet.{" "}
            <Link to="/" className="text-route underline">
              Rehearse your first one
            </Link>
          </li>
        )}
      </ul>
    </div>
  );
}
