import clsx from "clsx";
import type { DayDiff } from "../lib/types";
import { fmtClock, fmtDate } from "../lib/format";

const TAG: Record<string, string> = {
  removed: "Dropped",
  added: "Added",
  moved: "Moved",
  retimed: "New time",
};

export function DiffView({ diff }: { diff: DayDiff[] }) {
  return (
    <div className="space-y-4">
      {diff.map((d) => (
        <div key={d.day_index}>
          <div className="mb-1.5 text-sm font-medium text-ink-2">
            Day {d.day_index + 1}, {fmtDate(d.date)}
          </div>
          <div className="grid gap-3 text-sm sm:grid-cols-2">
            {(["before", "after"] as const).map((side) => (
              <ol
                key={side}
                className={clsx(
                  "min-w-0 space-y-1 rounded-lg p-2",
                  side === "before"
                    ? "bg-paper-2/60"
                    : "bg-route/8 ring-1 ring-route/25",
                )}
              >
                <li className="pb-1 text-xs text-ink-3">
                  {side === "before" ? "Now" : "With this fix"}
                </li>
                {d[side].map((row) => (
                  <li
                    key={row.stop_id}
                    className={clsx(
                      "flex gap-2",
                      row.status === "removed" && "text-ink-3 line-through",
                    )}
                  >
                    <span className="tabular w-[4.75rem] shrink-0 whitespace-nowrap text-ink-2">
                      {fmtClock(row.start)}
                    </span>
                    <span className="min-w-0 flex-1 truncate" title={row.name}>
                      {row.name}
                    </span>
                    {side === "after" && TAG[row.status] && (
                      <span className="shrink-0 text-xs font-medium text-route">
                        {TAG[row.status]}
                      </span>
                    )}
                    {side === "before" && row.status === "removed" && (
                      <span className="shrink-0 text-xs text-red no-underline">
                        Dropped
                      </span>
                    )}
                  </li>
                ))}
              </ol>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
