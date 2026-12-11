import { useState } from "react";
import { Link } from "react-router-dom";
import {
  FileText,
  Globe2,
  Minus,
  Play,
  Plus,
  Timer,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import clsx from "clsx";
import type { Severity } from "../lib/types";
import { SEVERITY, SeverityMark } from "../components/Severity";
import { WEIGHTS } from "../components/ScoreBreakdown";
import { GrowBar, Reveal, ScoreRing, SeverityBadge } from "../components/ui";

// Kept in step with docs/rule-catalogue.md and services/engine/rules.py.
const RULES: {
  group: string;
  rules: { id: string; severity: Severity; name: string; when: string }[];
}[] = [
  {
    group: "Time",
    rules: [
      {
        id: "impossible_leg",
        severity: "red",
        name: "Impossible leg",
        when: "The real drive takes over 25% longer than the plan allows, and at least 15 minutes more.",
      },
      {
        id: "closed_on_arrival",
        severity: "red",
        name: "Closed when you arrive",
        when: "You get there outside opening hours and would wait over an hour, or it's shut that day.",
      },
      {
        id: "missed_departure",
        severity: "red",
        name: "Missed departure",
        when: "You reach the bus, train, ferry or flight after it leaves.",
      },
      {
        id: "closing_soon",
        severity: "amber",
        name: "Closing soon",
        when: "The place closes before your visit is over.",
      },
    ],
  },
  {
    group: "Light and weather",
    rules: [
      {
        id: "missed_sun",
        severity: "red",
        name: "Missed sunrise or sunset",
        when: "You reach a sunset or sunrise spot less than 15 minutes before the moment.",
      },
      {
        id: "rain_risk",
        severity: "amber",
        name: "Likely rain",
        when: "An outdoor stop falls in hours with a 60% or higher chance of rain.",
      },
      {
        id: "heat_risk",
        severity: "amber",
        name: "Heat",
        when: "An outdoor stop falls in hours at 35 °C or more.",
      },
    ],
  },
  {
    group: "Money",
    rules: [
      {
        id: "over_budget",
        severity: "red",
        name: "Over budget",
        when: "Running spend per person passes the group budget, or someone's private cap.",
      },
    ],
  },
  {
    group: "Body",
    rules: [
      {
        id: "meal_gap",
        severity: "amber",
        name: "Meal gap",
        when: "More than 5 hours between meals while you're awake.",
      },
      {
        id: "fatigue",
        severity: "amber",
        name: "Too long a day",
        when: "Over 15 km on foot, or more than 16 hours awake.",
      },
    ],
  },
  {
    group: "Good to know",
    rules: [
      {
        id: "booking_needed",
        severity: "tip",
        name: "Book ahead",
        when: "Overnight buses, rafting, timed entries: things that sell out.",
      },
      {
        id: "backtracking",
        severity: "tip",
        name: "Better order",
        when: "Reordering sights saves over 30 minutes, and the reordered day rehearses no worse.",
      },
      {
        id: "unverified",
        severity: "tip",
        name: "Couldn't check",
        when: "Location, hours or price wasn't found, so the rehearsal used an estimate.",
      },
    ],
  },
];

const STEPS: { title: string; body: string; Icon: LucideIcon }[] = [
  {
    Icon: FileText,
    title: "Read the plan",
    body: "A language model turns a chat transcript, a list or a PDF into days, stops, times and legs. Every stop keeps the sentence it came from, so you can check the reading.",
  },
  {
    Icon: Globe2,
    title: "Look up the world",
    body: "Places and opening hours from OpenStreetMap, driving routes from OSRM, sun times for that date and place, the hourly forecast from Open-Meteo. All of it is saved with the plan, so the same plan always rehearses the same way.",
  },
  {
    Icon: Timer,
    title: "Play it minute by minute",
    body: "A simulator walks the trip: each arrival is the departure plus the routed time, scaled for the kind of road, plus a buffer for the way you travel. Thirteen rules read what happened. No language model is involved here.",
  },
  {
    Icon: Wrench,
    title: "Fix what breaks",
    body: "For each problem the engine tries small changes: move a time, reorder, swap, drop, change how you travel. Every candidate is rehearsed again and kept only if the problem is gone and nothing new breaks.",
  },
];

const ROADS: [string, number, string][] = [
  ["Highway", 1.05, "1.05×"],
  ["City", 1.15, "1.15×, 1.3× at rush hour"],
  ["Village", 1.2, "1.2×"],
  ["Ghat", 1.6, "1.6×"],
  ["Hill", 1.8, "1.8×"],
];

type Counts = Record<Severity, number>;
// Same formula as services/engine/rehearse.py: 100 − 25 per break − 8 per tight spot − 2 per tip, never below 0.
const scoreOf = (c: Counts) =>
  Math.max(
    0,
    100 - c.red * WEIGHTS.red - c.amber * WEIGHTS.amber - c.tip * WEIGHTS.tip,
  );
// The Gokarna sample as the engine rehearses it, before and after Fix all.
const GOKARNA_BEFORE: Counts = { red: 3, amber: 1, tip: 2 };
const GOKARNA_AFTER: Counts = { red: 0, amber: 1, tip: 1 };
const NOUNS: Record<Severity, [string, string, string]> = {
  red: ["Breaks", "break", "breaks"],
  amber: ["Tight", "tight spot", "tight spots"],
  tip: ["Tips", "tip", "tips"],
};
const WHAT: Record<Severity, string> = {
  red: "The plan fails here: a closed gate, a missed train, a sunset you won't see.",
  amber: "It works, just: a long day, a meal gap, rain on an outdoor stop.",
  tip: "Nothing fails, but worth knowing: book ahead, a better order, an estimate.",
};
const BAR: Record<Severity, string> = {
  red: "bg-red",
  amber: "bg-amber",
  tip: "bg-tip",
};

/** 100 points as a bar: what's left in the score's colour, then a block for every point taken off. */
function ScoreBar({ counts, label }: { counts: Counts; label: string }) {
  const score = scoreOf(counts);
  const parts: { k: Severity; w: number }[] = [];
  let room = 100 - score;
  for (const k of ["red", "amber", "tip"] as const)
    for (let i = 0; i < counts[k] && room > 0; i++) {
      const w = Math.min(WEIGHTS[k], room);
      parts.push({ k, w });
      room -= w;
    }
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-medium">{label}</span>
        <span className="tabular text-sm text-ink-2">
          100
          {(["red", "amber", "tip"] as const).map((k) =>
            counts[k] ? ` − ${counts[k] * WEIGHTS[k]}` : "",
          )}{" "}
          = <span className="font-semibold text-ink">{score}</span>
        </span>
      </div>
      <div
        className="mt-2 flex h-4 gap-0.5 overflow-hidden rounded-full bg-paper-2"
        role="img"
        aria-label={`${label}: ${counts.red} breaks, ${counts.amber} tight, ${counts.tip} tips. Score ${score}.`}
      >
        <span
          className={clsx(
            "h-full rounded-l-full transition-[width] duration-700",
            score >= 85
              ? "bg-route"
              : score >= 50
                ? "bg-marigold"
                : "bg-red/80",
          )}
          style={{ width: `${score}%` }}
        />
        {parts.map((p, i) => (
          <span
            key={i}
            className={clsx("h-full opacity-30", BAR[p.k])}
            style={{ width: `${p.w}%` }}
          />
        ))}
      </div>
    </div>
  );
}

function Stepper({
  k,
  value,
  onChange,
}: {
  k: Severity;
  value: number;
  onChange: (n: number) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-2">
      <span className="flex items-center gap-2">
        <SeverityBadge severity={k} />
        <span className="text-sm text-ink-3">−{WEIGHTS[k]} each</span>
      </span>
      <span className="flex items-center gap-1">
        <button
          type="button"
          onClick={() => onChange(Math.max(0, value - 1))}
          disabled={value === 0}
          aria-label={`One fewer ${NOUNS[k][1]}`}
          className="btn btn-icon btn-quiet"
        >
          <Minus className="size-4" />
        </button>
        <span
          className="tabular w-8 text-center font-semibold"
          aria-live="polite"
        >
          {value}
        </span>
        <button
          type="button"
          onClick={() => onChange(Math.min(9, value + 1))}
          disabled={value === 9}
          aria-label={`One more ${NOUNS[k][1]}`}
          className="btn btn-icon btn-quiet"
        >
          <Plus className="size-4" />
        </button>
      </span>
    </div>
  );
}

export function How() {
  const [tryIt, setTryIt] = useState<Counts>({ red: 1, amber: 2, tip: 1 });
  return (
    <div className="mx-auto max-w-5xl px-4 pb-28 pt-10 sm:px-8">
      <h1 className="h-page max-w-3xl">How a rehearsal works</h1>
      <p className="lede mt-5 max-w-2xl">
        A chatbot writes a plan from what sounds right. A rehearsal checks it
        against what is true: the roads, the opening hours, the sun, the
        forecast and your money, one minute at a time.
      </p>

      <section aria-labelledby="steps" className="mt-16">
        <h2 id="steps" className="sr-only">
          Four steps
        </h2>
        <ol className="relative grid gap-5 md:grid-cols-2 lg:grid-cols-4">
          <span
            aria-hidden
            className="route-rule absolute left-[12%] right-[12%] top-9 hidden lg:block"
          />
          {STEPS.map((s, i) => (
            <Reveal as="li" key={s.title} delay={i * 110} className="relative">
              <div className="card card-hover h-full p-5">
                <div className="flex items-center justify-between">
                  <span className="grid size-12 place-items-center rounded-full bg-route-wash text-route ring-4 ring-card">
                    <s.Icon className="size-5" />
                  </span>
                  <span className="tabular text-sm text-ink-3">
                    Step {i + 1} of 4
                  </span>
                </div>
                <h3 className="h-card mt-4">{s.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-2">
                  {s.body}
                </p>
              </div>
            </Reveal>
          ))}
        </ol>
      </section>

      <section aria-labelledby="score" className="mt-24">
        <Reveal>
          <h2 id="score" className="h-section">
            The Reality Score
          </h2>
          <p className="lede mt-3 max-w-2xl">
            Every plan starts at 100. Each problem takes points off by how badly
            it hurts the trip, and the score stops at 0.
          </p>
        </Reveal>

        <div className="mt-8 grid gap-4 md:grid-cols-3">
          {(["red", "amber", "tip"] as const).map((k, i) => (
            <Reveal key={k} delay={i * 90} className="card h-full p-5">
              <div className="flex items-center justify-between">
                <SeverityBadge severity={k} />
                <span
                  className={clsx(
                    "display text-3xl font-semibold tabular-nums",
                    SEVERITY[k].text,
                  )}
                >
                  −{WEIGHTS[k]}
                </span>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-ink-2">
                {WHAT[k]}
              </p>
              <GrowBar
                value={WEIGHTS[k]}
                barClass={BAR[k]}
                className="mt-4"
                label={`${WEIGHTS[k]} of 100 points for each ${NOUNS[k][1]}`}
              />
              <p className="mt-1.5 text-xs text-ink-3">
                {WEIGHTS[k]} of 100 points per {NOUNS[k][1]}
              </p>
            </Reveal>
          ))}
        </div>

        <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <Reveal className="card p-6">
            <h3 className="h-card">A real example: the Gokarna weekend</h3>
            <p className="mt-1 text-sm text-ink-2">
              The sample plan as a chatbot wrote it, and after Fix all
              rearranged it.
            </p>
            <div className="mt-6 space-y-6">
              <ScoreBar counts={GOKARNA_BEFORE} label="As written" />
              <ScoreBar counts={GOKARNA_AFTER} label="After Fix all" />
            </div>
            <div className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-xs text-ink-2">
              {(["red", "amber", "tip"] as const).map((k) => (
                <span key={k} className="inline-flex items-center gap-1.5">
                  <span
                    className={clsx("size-2.5 rounded-sm opacity-40", BAR[k])}
                  />
                  Points lost to {NOUNS[k][2]}
                </span>
              ))}
            </div>
          </Reveal>
          <Reveal delay={100} className="card p-6">
            <h3 className="h-card">Try it</h3>
            <p className="mt-1 text-sm text-ink-2">
              Add problems and see what the score would be.
            </p>
            <div className="mt-4 flex items-center gap-5">
              <ScoreRing score={scoreOf(tryIt)} size={84} />
              <p className="text-sm leading-relaxed text-ink-2">
                {scoreOf(tryIt) >= 85
                  ? "Works. Go."
                  : scoreOf(tryIt) >= 50
                    ? "Holds, with tight spots to watch."
                    : "Something will break. Fix it before you go."}
              </p>
            </div>
            <div className="mt-3 divide-y divide-line">
              {(["red", "amber", "tip"] as const).map((k) => (
                <Stepper
                  key={k}
                  k={k}
                  value={tryIt[k]}
                  onChange={(n) => setTryIt({ ...tryIt, [k]: n })}
                />
              ))}
            </div>
          </Reveal>
        </div>
        <p className="mt-5 max-w-2xl text-sm leading-relaxed text-ink-3">
          Next to the score you'll see how much of it is verified: the share of
          stops whose location, opening hours and price came from a source
          rather than an estimate.
        </p>
      </section>

      <section aria-labelledby="rules" className="mt-24">
        <Reveal>
          <h2 id="rules" className="h-section">
            What it checks
          </h2>
        </Reveal>
        <div className="mt-8 grid gap-4 md:grid-cols-2">
          {RULES.map((g, gi) => (
            <Reveal
              key={g.group}
              delay={(gi % 2) * 90}
              className={clsx(
                "card p-5",
                gi === RULES.length - 1 && "md:col-span-2",
              )}
            >
              <h3 className="h-card">{g.group}</h3>
              <ul className="mt-3 divide-y divide-line">
                {g.rules.map((r) => (
                  <li
                    key={r.id}
                    className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-2 py-3"
                  >
                    <SeverityMark severity={r.severity} className="mt-0.5" />
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{r.name}</span>
                        <span
                          className={clsx(
                            "badge",
                            r.severity === "red"
                              ? "badge-red"
                              : r.severity === "amber"
                                ? "badge-amber"
                                : "badge-tip",
                          )}
                        >
                          {SEVERITY[r.severity].label}
                        </span>
                      </div>
                      <p className="mt-1 text-sm text-ink-2">{r.when}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </Reveal>
          ))}
        </div>
      </section>

      <section
        aria-labelledby="roads"
        className="mt-24 grid gap-8 md:grid-cols-2 md:items-center"
      >
        <Reveal>
          <h2 id="roads" className="h-section">
            Why the ghat road takes 2 h 10
          </h2>
          <p className="mt-3 leading-relaxed text-ink-2">
            Map routing assumes you drive at the limit. Mountain switchbacks,
            village lanes and city traffic don't allow it, so each leg is scaled
            by its kind of road, then given a buffer for getting going: 10
            minutes for a cab, 20 for a bus, 90 for a flight.
          </p>
        </Reveal>
        <Reveal delay={100} className="card p-5">
          <dl className="space-y-3.5">
            {ROADS.map(([k, f, v]) => (
              <div key={k}>
                <div className="flex items-baseline justify-between gap-3">
                  <dt className="font-medium">{k}</dt>
                  <dd className="tabular text-sm text-ink-2">{v}</dd>
                </div>
                <GrowBar
                  value={(f - 1) * 100}
                  barClass={f >= 1.5 ? "bg-marigold" : "bg-route"}
                  className="mt-1.5"
                />
              </div>
            ))}
          </dl>
          <p className="mt-4 text-xs text-ink-3">
            Bars show the time added on top of what map routing says, up to
            double.
          </p>
        </Reveal>
      </section>

      <section aria-labelledby="bench" className="mt-24">
        <Reveal>
          <h2 id="bench" className="h-section">
            How well it works
          </h2>
        </Reveal>
        <dl className="mt-8 grid grid-cols-2 gap-4 md:grid-cols-4">
          {[
            ["100%", "of labelled problems found"],
            [
              "86%",
              "of flags were real problems; the rest were reorder tips nobody labelled",
            ],
            ["4 of 4", "plans with a breaking problem cleared by Fix all"],
            ["1.6 ms", "to rehearse a three-day trip"],
          ].map(([n, l], i) => (
            <Reveal key={l} delay={i * 80} className="card p-5">
              <dt className="sr-only">{l}</dt>
              <dd>
                <span className="display block text-4xl font-semibold tabular-nums text-route">
                  {n}
                </span>
                <span className="mt-2 block text-sm leading-snug text-ink-2">
                  {l}
                </span>
              </dd>
            </Reveal>
          ))}
        </dl>
        <p className="mt-5 max-w-2xl text-sm leading-relaxed text-ink-3">
          Measured on a development set of 5 plans and 19 problems, labelled by
          the person who wrote the rules. That shows it catches what it was
          built to catch, not how it does on plans it hasn't seen. A set
          labelled by other people is next.
        </p>
      </section>

      <Reveal className="mt-24">
        <div className="card flex flex-wrap items-center justify-between gap-4 bg-ink p-6 text-white sm:p-8">
          <div>
            <h2 className="h-card text-2xl">Got a plan from a chatbot?</h2>
            <p className="mt-1 text-white/75">
              Paste it in, or watch a sample weekend break first.
            </p>
          </div>
          <Link to="/#yours" className="btn btn-primary btn-lg">
            <Play className="size-4" fill="currentColor" /> Rehearse a plan
          </Link>
        </div>
      </Reveal>
    </div>
  );
}
