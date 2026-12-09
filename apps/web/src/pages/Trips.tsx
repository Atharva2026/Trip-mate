import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, editTokens } from "../lib/api";
import { fmtDate } from "../lib/format";

export function Trips() {
  const ids = Object.keys(editTokens());
  const q = useQuery({ queryKey: ["trips", ids.join(",")], queryFn: () => api.plans(ids) });
  return (
    <div className="mx-auto max-w-3xl px-4 pb-20 pt-8 sm:px-8">
      <h1 className="display text-4xl font-semibold">My trips</h1>
      <p className="mt-1 text-ink-2">Plans made on this device, and plans saved to your account.</p>
      <ul className="mt-6 divide-y divide-line border-y border-line">
        {q.data?.map((p) => (
          <li key={p.id}>
            <Link to={`/p/${p.id}`} className="flex items-center gap-4 py-4 hover:bg-white/60">
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{p.title}</span>
                <span className="text-sm text-ink-2">
                  {p.destination || "Somewhere"}
                  {"start_date" in p && (p as { start_date?: string }).start_date ? `, from ${fmtDate((p as { start_date: string }).start_date)}` : ""}
                  {p.status === "error" ? ", couldn't be read" : p.status === "parsing" ? ", still reading" : ""}
                </span>
              </span>
              {p.latest_rehearsal && <span className="tabular text-sm text-ink-2">Score {p.latest_rehearsal.score}</span>}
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
