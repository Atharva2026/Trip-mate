import type { CSSProperties } from "react";
import { Moon, Sun } from "lucide-react";
import clsx from "clsx";
import { skyGradient } from "../lib/sky";
import { SEVERITY, SeverityMark } from "./Severity";
import type { Severity } from "../lib/types";

// Day 2 of the Gokarna sample, exactly as the engine rehearses it (see data/samples/gokarna.json).
const M0 = 6 * 60;
const M1 = 21 * 60 + 30;
const RISE = 6 * 60 + 47;
const SET = 18 * 60 + 5;
const hm = (s: string) => {
  const [h, m] = s.split(":").map(Number);
  return h * 60 + m;
};
type Block = { name: string; from: string; to: string };
const PLAN: Block[] = [
  { name: "Breakfast", from: "7:00", to: "7:40" },
  { name: "Yana Caves", from: "8:50", to: "10:50" },
  { name: "Vibhooti Falls", from: "11:30", to: "13:00" },
  { name: "Lunch", from: "13:15", to: "14:15" },
  { name: "Mirjan Fort", from: "15:30", to: "16:45" },
  { name: "Om Beach", from: "17:40", to: "18:40" },
  { name: "Dinner", from: "19:30", to: "21:00" },
];
const REAL: Block[] = [
  { name: "Breakfast", from: "7:00", to: "7:40" },
  { name: "Yana Caves", from: "9:50", to: "11:50" },
  { name: "Vibhooti Falls", from: "12:41", to: "14:11" },
  { name: "Lunch", from: "14:13", to: "15:13" },
  { name: "Mirjan Fort", from: "16:08", to: "17:23" },
  { name: "Om Beach", from: "18:04", to: "19:04" },
  { name: "Dinner", from: "19:30", to: "21:00" },
];
const PROBLEMS: { at: string; severity: Severity; title: string; body: string }[] = [
  { at: "9:50", severity: "red", title: "Ghat road: 2 h 10 min, not 50 min", body: "You reach Yana Caves at 9:50 am, an hour behind the plan." },
  { at: "12:40", severity: "amber", title: "Meal gap", body: "6.6 hours between breakfast and lunch." },
  { at: "18:04", severity: "red", title: "Missed sunset", body: "You reach Om Beach at 6:04 pm. The sun sets at 6:05." },
];
const SWEEP_S = 4.2;
const DELAY_S = 0.4;
const x = (min: number) => ((min - M0) / (M1 - M0)) * 100;
const pos = (s: string) => `${x(hm(s))}%`;
const width = (b: Block) => `${x(hm(b.to)) - x(hm(b.from))}%`;
const revealAt = (s: string): CSSProperties => ({ animationDelay: `${DELAY_S + (SWEEP_S * x(hm(s))) / 100}s` });
const TICKS = ["6:00", "9:00", "12:00", "15:00", "18:00", "21:00"];
const tickLabel = (s: string) => {
  const h = hm(s) / 60;
  return `${h % 12 || 12} ${h < 12 ? "am" : "pm"}`;
};

export function HeroRehearsal() {
  return (
    <figure aria-labelledby="hero-cap">
      <figcaption id="hero-cap" className="mb-3 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 text-sm text-ink-2">
        <span>
          <span className="font-medium text-ink">Day 2 of a Gokarna weekend</span>, as a chatbot planned it and as it actually plays out
        </span>
        <span className="hero-reveal text-ink-3 tabular-nums" style={revealAt("21:30")}>
          Reality Score <span className="font-semibold text-red">13</span>, <span className="font-semibold text-route">90</span> after Fix all
        </span>
      </figcaption>

      <div className="sm:grid sm:grid-cols-[4.75rem_minmax(0,1fr)]">
        <div aria-hidden className="relative hidden h-32 text-xs text-ink-2 sm:block sm:h-36">
          <span className="absolute top-[34%] -translate-y-1/2">Plan</span>
          <span className="absolute top-[66%] -translate-y-1/2 font-medium text-ink">Rehearsed</span>
        </div>
      <div className="relative">
        {/* The sky over the day */}
        <div
          className="relative h-32 overflow-hidden rounded-2xl shadow-[inset_0_0_0_1px_rgb(19_32_42/0.06)] sm:h-36"
          style={{ background: skyGradient(M0, M1, RISE, SET, 40) }}
          role="img"
          aria-label="Planned and rehearsed timeline for the day. The rehearsal runs an hour late from Yana Caves onwards and reaches Om Beach after sunset."
        >
          <Sun aria-hidden className="absolute top-3 size-4 -translate-x-1/2 text-white/90" style={{ left: pos("6:47") }} strokeWidth={2.4} />
          <Moon aria-hidden className="absolute top-3 size-4 -translate-x-1/2 text-white/80" style={{ left: pos("19:30") }} strokeWidth={2.2} />

          {PLAN.map((b) => (
            <span
              key={`p-${b.name}`}
              className="absolute top-[34%] h-3.5 -translate-y-1/2 rounded-full border border-dashed border-ink/40 bg-white/35"
              style={{ left: pos(b.from), width: width(b) }}
            />
          ))}

          {REAL.map((b) => (
            <span
              key={`r-${b.name}`}
              className="hero-reveal absolute top-[66%] h-3.5 -translate-y-1/2 rounded-full bg-white shadow-[0_1px_3px_rgb(19_32_42/0.25)]"
              style={{ left: pos(b.from), width: width(b), ...revealAt(b.from) }}
              title={`${b.name}, ${b.from} to ${b.to}`}
            />
          ))}

          {PROBLEMS.map((p) => (
            <span
              key={p.at}
              className={clsx("hero-reveal absolute bottom-0 top-0 w-px", p.severity === "red" ? "bg-red/70" : "bg-amber/70")}
              style={{ left: pos(p.at), ...revealAt(p.at) }}
            />
          ))}

          <span
            aria-hidden
            className="hero-playhead absolute bottom-0 top-0 w-0.5 -translate-x-1/2 bg-ink shadow-[0_0_0_2px_rgb(255_255_255/0.7)]"
            style={{ "--end": "100%" } as CSSProperties}
          />
        </div>

        {/* Hour ticks */}
        <div aria-hidden className="relative mt-2 h-4 text-xs text-ink-3">
          {TICKS.map((t) => (
            <span key={t} className="tabular absolute -translate-x-1/2 whitespace-nowrap first:translate-x-0" style={{ left: pos(t) }}>
              {tickLabel(t)}
            </span>
          ))}
        </div>

        {/* What broke, pinned under the moment it broke */}
        <ol className="mt-5 space-y-4 md:relative md:mt-6 md:h-48 md:space-y-0">
          {PROBLEMS.map((p, i) => (
            <li
              key={p.at}
              className={clsx("hero-reveal flex gap-2.5 md:absolute md:w-56 md:border-l-2 md:pl-3", i % 2 ? "md:top-[6.5rem]" : "md:top-0", p.severity === "red" ? "md:border-red/60" : "md:border-amber/60")}
              style={{ left: `min(${pos(p.at)}, calc(100% - 14rem))`, ...revealAt(p.at) }}
            >
              <span className="mt-0.5 md:hidden">
                <SeverityMark severity={p.severity} />
              </span>
              <div>
                <div className={clsx("flex items-center gap-1.5 font-medium", SEVERITY[p.severity].text)}>
                  <span className="hidden md:inline-flex">
                    <SeverityMark severity={p.severity} />
                  </span>
                  {p.title}
                </div>
                <p className="mt-0.5 text-sm leading-snug text-ink-2">{p.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
      </div>
    </figure>
  );
}
