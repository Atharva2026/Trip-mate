import clsx from "clsx";
import type { Meters as M } from "../lib/types";
import { inr } from "../lib/format";

function Bar({ value, max, warn }: { value: number; max: number; warn: number }) {
  const pct = Math.min(100, (value / max) * 100);
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-paper-2">
      <div className={clsx("h-full rounded-full transition-[width] duration-300", value > warn ? "bg-red" : value > warn * 0.85 ? "bg-amber" : "bg-route")} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function Meters({ m }: { m: M }) {
  const budget = m.budget_pp ?? 0;
  return (
    <dl className="grid grid-cols-2 gap-x-5 gap-y-3 text-sm">
      <div className="col-span-2">
        <dt className="flex justify-between text-ink-2">
          <span>Spent per person</span>
          <span className="tabular text-ink">
            {inr(m.spend_pp)}
            {budget ? <span className="text-ink-3"> of {inr(budget)}</span> : null}
          </span>
        </dt>
        <dd className="mt-1.5">{budget ? <Bar value={m.spend_pp} max={budget * 1.15} warn={budget} /> : <span className="text-xs text-ink-3">No budget set</span>}</dd>
      </div>
      <div>
        <dt className="text-ink-2">Walked today</dt>
        <dd className="tabular mt-0.5">{m.walk_km_today.toFixed(1)} km</dd>
        <Bar value={m.walk_km_today} max={20} warn={15} />
      </div>
      <div>
        <dt className="text-ink-2">Awake</dt>
        <dd className="tabular mt-0.5">{m.awake_h.toFixed(1)} h</dd>
        <Bar value={m.awake_h} max={20} warn={16} />
      </div>
      <div className="col-span-2 flex justify-between text-ink-2">
        <span>Outdoors in likely rain</span>
        <span className={clsx("tabular", m.rain_risk_outdoor_h > 0 ? "text-amber" : "text-ink")}>{m.rain_risk_outdoor_h.toFixed(1)} h</span>
      </div>
    </dl>
  );
}
