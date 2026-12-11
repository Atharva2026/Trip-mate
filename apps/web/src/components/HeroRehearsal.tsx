import { useState, type CSSProperties } from "react";
import {
  ArrowRight,
  CalendarClock,
  ChevronDown,
  Loader2,
  Moon,
  Play,
  Sun,
} from "lucide-react";
import clsx from "clsx";
import { skyGradient } from "../lib/sky";
import { SEVERITY } from "./Severity";
import { ScoreRing, SeverityBadge } from "./ui";
import type { Severity } from "../lib/types";

// Day 2 of the Gokarna sample, exactly as the engine rehearses it (see data/samples/gokarna.json).
// Scores are the sample's real ones: 13 as written (3 break, 1 tight, 2 tips), 90 after Fix all.
const M0 = 6 * 60;
const M1 = 21 * 60 + 30;
const SCORE = 13;
const FIXED = 90;
const hm = (s: string) => {
  const [h, m] = s.split(":").map(Number);
  return h * 60 + m;
};
const clock = (s: string) => {
  const m = hm(s);
  const h = Math.floor(m / 60);
  return `${h % 12 || 12}:${String(m % 60).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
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
const PROBLEMS: {
  at: string;
  severity: Severity;
  title: string;
  body: string;
  affects: string;
  cost: string;
  evidence: [string, string][];
}[] = [
  {
    at: "9:50",
    severity: "red",
    title: "Ghat road: 2 h 10 min, not 50 min",
    body: "You reach Yana Caves at 9:50 am, an hour behind the plan.",
    affects: "Yana Caves",
    cost: "1 h late",
    evidence: [
      [
        "Cab 48 km: 75 min routing, ghat road ×1.6, +10 min buffer = 2 h 10 min",
        "OSRM",
      ],
      ["Plan says 50 min", "Plan text"],
    ],
  },
  {
    at: "12:40",
    severity: "amber",
    title: "Meal gap",
    body: "No meal from 7:40 am until lunch at 2:13 pm.",
    affects: "Breakfast to lunch",
    cost: "6.6 h without food",
    evidence: [
      [
        "Meal stops on Day 2: breakfast at the homestay, lunch at a dhaba, dinner at Namaste Cafe",
        "Simulated day",
      ],
    ],
  },
  {
    at: "18:04",
    severity: "red",
    title: "Missed sunset",
    body: "You reach Om Beach at 6:04 pm. The sun sets at 6:05.",
    affects: "Sunset at Om Beach",
    cost: "14 min too late",
    evidence: [
      ["Sunset 6:05 pm on Sun 13 Dec; be there by 5:50 pm", "Sun table (NOAA)"],
    ],
  },
];
const SWEEP_S = 4.2;
const DELAY_S = 0.4;
const x = (min: number) => ((min - M0) / (M1 - M0)) * 100;
const pos = (s: string) => `${x(hm(s))}%`;
const width = (b: Block) => `${x(hm(b.to)) - x(hm(b.from))}%`;
const revealAt = (s: string): CSSProperties => ({
  animationDelay: `${DELAY_S + (SWEEP_S * x(hm(s))) / 100}s`,
});
const TICKS = ["6:00", "9:00", "12:00", "15:00", "18:00", "21:00"];
const tickLabel = (s: string) => {
  const h = hm(s) / 60;
  return `${h % 12 || 12} ${h < 12 ? "am" : "pm"}`;
};
const slip = (i: number) => hm(REAL[i].from) - hm(PLAN[i].from);
const slipLabel = (m: number) =>
  m <= 0
    ? "On time"
    : m < 60
      ? `${m} min late`
      : `${Math.floor(m / 60)} h ${m % 60 ? `${m % 60} min ` : ""}late`;

export function HeroRehearsal({
  onTry,
  trying,
}: {
  onTry?: () => void;
  trying?: boolean;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [active, setActive] = useState<number | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const endMs = (DELAY_S + SWEEP_S) * 1000;
  return (
    <figure aria-labelledby="hero-cap">
      <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-4">
        <figcaption id="hero-cap" className="max-w-md">
          <span className="h-card block">Day 2 of a Gokarna weekend</span>
          <span className="mt-1 block text-sm leading-relaxed text-ink-2">
            As a chatbot planned it, and as it actually plays out against the
            roads and the sun. Point at any stop or problem.
          </span>
        </figcaption>
        <div
          className="hero-reveal flex items-center gap-3"
          style={revealAt("21:30")}
        >
          <ScoreRing
            score={SCORE}
            size={60}
            label="Reality Score"
            delay={endMs}
          />
          <ArrowRight aria-hidden className="mb-5 size-4 text-ink-3" />
          <ScoreRing
            score={FIXED}
            size={60}
            label="After Fix all"
            delay={endMs + 500}
          />
        </div>
      </div>

      <div
        aria-hidden
        className="mt-5 flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-ink-2 sm:hidden"
      >
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-6 rounded-full border border-dashed border-ink/50 bg-white/40" />
          Plan
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-6 rounded-full bg-ink/80" /> Rehearsed
        </span>
      </div>

      <div className="mt-4 sm:mt-6 sm:grid sm:grid-cols-[6rem_minmax(0,1fr)]">
        <div
          aria-hidden
          className="relative hidden h-36 pt-4 text-xs sm:block sm:h-40"
        >
          <span className="absolute top-[38%] inline-flex -translate-y-1/2 items-center gap-1.5 text-ink-2">
            <CalendarClock className="size-3.5" /> Plan
          </span>
          <span className="absolute top-[70%] inline-flex -translate-y-1/2 items-center gap-1.5 font-semibold text-ink">
            <Play className="size-3.5" fill="currentColor" /> Rehearsed
          </span>
        </div>
        <div className="relative pt-4">
          {/* Problem markers, above the sky */}
          {PROBLEMS.map((p, i) => (
            <button
              key={p.at}
              type="button"
              onClick={() => setActive(active === i ? null : i)}
              onMouseEnter={() => setActive(i)}
              aria-label={`${SEVERITY[p.severity].label} at ${clock(p.at)}: ${p.title}`}
              aria-pressed={active === i}
              className={clsx(
                "hero-reveal absolute top-0 z-10 size-3.5 -translate-x-1/2 rotate-45 rounded-[3px] border-2 border-white shadow-[var(--shadow-soft)] transition-transform duration-200 hover:scale-125",
                p.severity === "red" ? "bg-red" : "bg-amber",
                active === i && "scale-125 ring-2 ring-ink/30",
              )}
              style={{ left: pos(p.at), ...revealAt(p.at) }}
            />
          ))}

          {/* The sky over the day */}
          <div
            className="relative h-32 overflow-hidden rounded-[var(--radius-tile)] shadow-[inset_0_0_0_1px_rgb(19_32_42/0.06)] sm:h-36"
            style={{
              background: skyGradient(M0, M1, 6 * 60 + 47, 18 * 60 + 5, 40),
            }}
            role="group"
            aria-label="Planned and rehearsed timeline for the day. The rehearsal runs an hour late from Yana Caves onwards and reaches Om Beach after sunset."
            onMouseLeave={() => setHover(null)}
          >
            <Sun
              aria-hidden
              className="absolute top-2.5 size-4 -translate-x-1/2 text-white/90"
              style={{ left: pos("6:47") }}
              strokeWidth={2.4}
            />
            <Moon
              aria-hidden
              className="absolute top-2.5 size-4 -translate-x-1/2 text-white/80"
              style={{ left: pos("19:30") }}
              strokeWidth={2.2}
            />

            {PLAN.map((b, i) => (
              <span
                key={`p-${b.name}`}
                aria-hidden
                className={clsx(
                  "absolute top-[38%] h-4 -translate-y-1/2 rounded-full border border-dashed transition-colors",
                  hover === i
                    ? "border-ink/70 bg-white/70"
                    : "border-ink/40 bg-white/35",
                )}
                style={{ left: pos(b.from), width: width(b) }}
              />
            ))}

            {PROBLEMS.map((p, i) => (
              <span
                key={p.at}
                aria-hidden
                className={clsx(
                  "hero-reveal absolute bottom-0 top-0 w-px transition-[width,background-color]",
                  p.severity === "red" ? "bg-red/70" : "bg-amber/70",
                  active === i && "w-0.5",
                )}
                style={{ left: pos(p.at), ...revealAt(p.at) }}
              />
            ))}

            {REAL.map((b, i) => {
              const late = slip(i);
              return (
                <button
                  key={`r-${b.name}`}
                  type="button"
                  onMouseEnter={() => setHover(i)}
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(null)}
                  aria-label={`${b.name}: planned ${clock(PLAN[i].from)}, rehearsed ${clock(b.from)} to ${clock(b.to)}. ${slipLabel(late)}.`}
                  className={clsx(
                    "hero-reveal absolute top-[70%] flex h-6 -translate-y-1/2 items-center overflow-hidden rounded-full px-2 text-[0.6875rem] font-semibold shadow-[0_1px_3px_rgb(19_32_42/0.25)] transition-[transform,box-shadow] duration-200 hover:z-10 hover:scale-y-110 focus-visible:z-10",
                    late >= 30 ? "bg-white text-red" : "bg-white text-ink",
                    hover === i && "ring-2 ring-ink/40",
                  )}
                  style={{
                    left: pos(b.from),
                    width: width(b),
                    ...revealAt(b.from),
                  }}
                >
                  <span className="truncate">{b.name}</span>
                </button>
              );
            })}

            <span
              aria-hidden
              className="hero-playhead absolute bottom-0 top-0 w-0.5 -translate-x-1/2 bg-ink shadow-[0_0_0_2px_rgb(255_255_255/0.7)]"
              style={{ "--end": "100%" } as CSSProperties}
            >
              <span className="absolute -top-0.5 left-1/2 size-2.5 -translate-x-1/2 rounded-full bg-ink ring-2 ring-white" />
            </span>
          </div>

          {/* What a stop looks like up close */}
          {hover !== null && (
            <div
              role="status"
              className="pop-in pointer-events-none absolute bottom-full z-20 mb-2 w-56 -translate-x-1/2 rounded-[var(--radius-tile)] bg-ink px-3 py-2.5 text-xs text-white shadow-[var(--shadow-pop)]"
              style={{
                left: `clamp(7rem, ${x((hm(REAL[hover].from) + hm(REAL[hover].to)) / 2)}%, calc(100% - 7rem))`,
              }}
            >
              <div className="text-sm font-semibold">{REAL[hover].name}</div>
              <div className="mt-1 flex justify-between gap-3 text-white/70">
                <span>Planned</span>
                <span className="tabular-nums">
                  {clock(PLAN[hover].from)} to {clock(PLAN[hover].to)}
                </span>
              </div>
              <div className="flex justify-between gap-3">
                <span>Rehearsed</span>
                <span className="tabular-nums">
                  {clock(REAL[hover].from)} to {clock(REAL[hover].to)}
                </span>
              </div>
              <div
                className={clsx(
                  "mt-1.5 font-semibold",
                  slip(hover) >= 30 ? "text-[#ff9b8f]" : "text-[#8fe3d5]",
                )}
              >
                {slipLabel(slip(hover))}
              </div>
            </div>
          )}

          {/* Hour ticks */}
          <div aria-hidden className="relative mt-2 h-4 text-xs text-ink-3">
            {TICKS.map((t) => (
              <span
                key={t}
                className="tabular absolute -translate-x-1/2 whitespace-nowrap first:translate-x-0 last:-translate-x-full"
                style={{ left: pos(t) }}
              >
                {tickLabel(t)}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* What broke */}
      <ol className="mt-6 grid gap-3 md:grid-cols-3">
        {PROBLEMS.map((p, i) => (
          <li
            key={p.at}
            className="hero-reveal"
            style={revealAt(p.at)}
            onMouseEnter={() => setActive(i)}
          >
            <div
              className={clsx(
                "h-full rounded-[var(--radius-tile)] bg-card p-4 shadow-[inset_0_0_0_1px_var(--color-line)] transition-[box-shadow,transform] duration-300",
                active === i &&
                  (p.severity === "red"
                    ? "-translate-y-0.5 shadow-[inset_0_0_0_2px_rgb(200_55_45/0.55),var(--shadow-card)]"
                    : "-translate-y-0.5 shadow-[inset_0_0_0_2px_rgb(168_111_0/0.5),var(--shadow-card)]"),
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <SeverityBadge severity={p.severity} />
                <span className="tabular text-xs text-ink-3">
                  {clock(p.at)}
                </span>
              </div>
              <h3
                className={clsx(
                  "mt-2 font-semibold leading-snug",
                  SEVERITY[p.severity].text,
                )}
              >
                {p.title}
              </h3>
              <p className="mt-1 text-sm leading-snug text-ink-2">{p.body}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <span className="badge badge-quiet">{p.affects}</span>
                <span
                  className={clsx(
                    "badge",
                    p.severity === "red" ? "badge-red" : "badge-amber",
                  )}
                >
                  {p.cost}
                </span>
              </div>
              <button
                type="button"
                aria-expanded={open === i}
                onClick={() => setOpen(open === i ? null : i)}
                className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-route hover:underline"
              >
                How we know
                <ChevronDown
                  className={clsx(
                    "size-4 transition-transform duration-200",
                    open === i && "rotate-180",
                  )}
                />
              </button>
              {open === i && (
                <ul className="pop-in mt-2 space-y-1.5 text-xs">
                  {p.evidence.map(([label, source]) => (
                    <li
                      key={label}
                      className="border-l-2 border-route/40 pl-2.5"
                    >
                      <span className="text-ink">{label}</span>
                      <span className="block text-ink-3">{source}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </li>
        ))}
      </ol>

      {onTry && (
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-tile)] bg-route-wash px-4 py-3">
          <p className="text-sm text-ink-2">
            <span className="font-semibold text-ink">Fix all</span> moves the
            day around until nothing breaks: 13 becomes 90.
          </p>
          <button
            type="button"
            onClick={onTry}
            disabled={trying}
            className="btn btn-sm btn-teal"
          >
            {trying ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Play className="size-3.5" fill="currentColor" />
            )}
            Open this weekend and fix it
          </button>
        </div>
      )}
    </figure>
  );
}
