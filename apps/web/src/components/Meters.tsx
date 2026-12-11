import type { ReactNode } from "react";
import clsx from "clsx";
import { CloudRain, Footprints, Hourglass, Wallet } from "lucide-react";
import type { Meters as M } from "../lib/types";
import { inr } from "../lib/format";

type Tone = "ok" | "near" | "over";
const tone = (value: number, warn: number): Tone =>
  value > warn ? "over" : value > warn * 0.85 ? "near" : "ok";
const BAR: Record<Tone, string> = {
  ok: "bg-route",
  near: "bg-amber",
  over: "bg-red",
};
const TEXT: Record<Tone, string> = {
  ok: "text-ink",
  near: "text-amber",
  over: "text-red",
};

function Bar({ value, max, t }: { value: number; max: number; t: Tone }) {
  return (
    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-paper-2">
      <div
        className={clsx(
          "h-full rounded-full transition-[width,background-color] duration-300",
          BAR[t],
        )}
        style={{ width: `${Math.min(100, (value / max) * 100)}%` }}
      />
    </div>
  );
}

function Metric({
  icon,
  label,
  value,
  sub,
  t = "ok",
  className,
  children,
}: {
  icon: ReactNode;
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  t?: Tone;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div className={clsx("tile p-3", className)}>
      <dt className="flex items-center gap-1.5 text-xs font-medium text-ink-2">
        <span className="text-ink-3">{icon}</span>
        {label}
      </dt>
      <dd className="mt-1">
        <span
          className={clsx(
            "tabular text-lg font-semibold leading-none",
            TEXT[t],
          )}
        >
          {value}
        </span>
        {sub && <span className="ml-1 text-xs text-ink-3">{sub}</span>}
        {children}
      </dd>
    </div>
  );
}

/** Running totals at the current minute: money, feet, hours awake, time out in the rain. */
export function Meters({ m }: { m: M }) {
  const budget = m.budget_pp ?? 0;
  const spend = budget ? tone(m.spend_pp, budget) : "ok";
  const walk = tone(m.walk_km_today, 15);
  const awake = tone(m.awake_h, 16);
  const wet = m.rain_risk_outdoor_h > 0 ? "near" : "ok";
  return (
    <dl className="grid grid-cols-3 gap-2">
      <Metric
        icon={<Wallet className="size-3.5" />}
        label="Spent per person"
        value={inr(m.spend_pp)}
        sub={budget ? `of ${inr(budget)}` : "no budget set"}
        t={spend}
        className="col-span-3"
      >
        {budget > 0 && <Bar value={m.spend_pp} max={budget * 1.15} t={spend} />}
      </Metric>
      <Metric
        icon={<Footprints className="size-3.5" />}
        label="Walked"
        value={m.walk_km_today.toFixed(1)}
        sub="km"
        t={walk}
      >
        <Bar value={m.walk_km_today} max={20} t={walk} />
      </Metric>
      <Metric
        icon={<Hourglass className="size-3.5" />}
        label="Awake"
        value={m.awake_h.toFixed(1)}
        sub="h"
        t={awake}
      >
        <Bar value={m.awake_h} max={20} t={awake} />
      </Metric>
      <Metric
        icon={<CloudRain className="size-3.5" />}
        label="In rain"
        value={m.rain_risk_outdoor_h.toFixed(1)}
        sub="h"
        t={wet}
      >
        <span className="mt-2 block text-[0.6875rem] leading-tight text-ink-3">
          outdoors, likely rain
        </span>
      </Metric>
    </dl>
  );
}
