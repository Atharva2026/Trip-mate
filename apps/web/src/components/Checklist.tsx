import { useEffect, useState } from "react";
import clsx from "clsx";
import { Check } from "lucide-react";
import type { ChecklistItem } from "../lib/types";

const GROUPS: { id: ChecklistItem["group"]; title: string }[] = [
  { id: "book", title: "Book" },
  { id: "pack", title: "Pack" },
  { id: "day", title: "On the day" },
];

const storeKey = (planId: string) => `tripmate.checks.${planId}`;

function useChecks(planId: string) {
  const [done, setDone] = useState<Set<string>>(() => {
    try {
      return new Set(
        JSON.parse(localStorage.getItem(storeKey(planId)) || "[]"),
      );
    } catch {
      return new Set();
    }
  });
  useEffect(() => {
    localStorage.setItem(storeKey(planId), JSON.stringify([...done]));
  }, [planId, done]);
  const toggle = (id: string) =>
    setDone((d) => {
      const n = new Set(d);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  return { done, toggle };
}

/** "Before you go": what to book, pack and remember, from the rehearsal. Ticks stay on this device. */
export function Checklist({
  planId,
  items,
}: {
  planId: string;
  items: ChecklistItem[];
}) {
  const { done, toggle } = useChecks(planId);
  if (!items.length) return null;
  const count = items.filter((i) => done.has(i.id)).length;
  return (
    <section aria-labelledby="prep" className="mt-16 border-t border-line pt-8">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="prep" className="display text-3xl font-medium">
          Before you go
        </h2>
        <p className="tabular text-sm text-ink-3" aria-live="polite">
          {count} of {items.length} done
        </p>
      </div>
      <div className="mt-6 grid gap-8 sm:grid-cols-[repeat(auto-fit,minmax(15rem,1fr))]">
        {GROUPS.map((g) => {
          const list = items.filter((i) => i.group === g.id);
          if (!list.length) return null;
          return (
            <div key={g.id}>
              <h3 className="text-sm font-medium text-ink-2">{g.title}</h3>
              <ul className="mt-2 space-y-1">
                {list.map((i) => {
                  const on = done.has(i.id);
                  return (
                    <li key={i.id}>
                      <label className="-mx-2 flex cursor-pointer items-start gap-3 rounded-lg p-2 hover:bg-paper-2">
                        <input
                          type="checkbox"
                          className="peer sr-only"
                          checked={on}
                          onChange={() => toggle(i.id)}
                        />
                        <span
                          aria-hidden
                          className={clsx(
                            "mt-0.5 grid size-5 shrink-0 place-items-center rounded-md ring-1 transition-colors peer-focus-visible:ring-2 peer-focus-visible:ring-route",
                            on
                              ? "bg-route text-white ring-route"
                              : "bg-card ring-line",
                          )}
                        >
                          {on && <Check className="size-3.5" strokeWidth={3} />}
                        </span>
                        <span className="min-w-0">
                          <span
                            className={clsx(
                              "block font-medium",
                              on &&
                                "text-ink-3 line-through decoration-ink-3/60",
                            )}
                          >
                            {i.text}
                          </span>
                          {i.detail && (
                            <span
                              className={clsx(
                                "mt-0.5 block text-sm",
                                on ? "text-ink-3" : "text-ink-2",
                              )}
                            >
                              {i.detail}
                            </span>
                          )}
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  );
}
