import { Link } from "react-router-dom";
import { Play } from "lucide-react";
import type { Severity } from "../lib/types";
import { SEVERITY, SeverityMark } from "../components/Severity";

// Kept in step with docs/rule-catalogue.md and services/engine/rules.py.
const RULES: { group: string; rules: { id: string; severity: Severity; name: string; when: string }[] }[] = [
  {
    group: "Time",
    rules: [
      { id: "impossible_leg", severity: "red", name: "Impossible leg", when: "The real drive takes over 25% longer than the plan allows, and at least 15 minutes more." },
      { id: "closed_on_arrival", severity: "red", name: "Closed when you arrive", when: "You get there outside opening hours and would wait over an hour, or it's shut that day." },
      { id: "missed_departure", severity: "red", name: "Missed departure", when: "You reach the bus, train, ferry or flight after it leaves." },
      { id: "closing_soon", severity: "amber", name: "Closing soon", when: "The place closes before your visit is over." },
    ],
  },
  {
    group: "Light and weather",
    rules: [
      { id: "missed_sun", severity: "red", name: "Missed sunrise or sunset", when: "You reach a sunset or sunrise spot less than 15 minutes before the moment." },
      { id: "rain_risk", severity: "amber", name: "Likely rain", when: "An outdoor stop falls in hours with a 60% or higher chance of rain." },
      { id: "heat_risk", severity: "amber", name: "Heat", when: "An outdoor stop falls in hours at 35 °C or more." },
    ],
  },
  {
    group: "Money",
    rules: [{ id: "over_budget", severity: "red", name: "Over budget", when: "Running spend per person passes the group budget, or someone's private cap." }],
  },
  {
    group: "Body",
    rules: [
      { id: "meal_gap", severity: "amber", name: "Meal gap", when: "More than 5 hours between meals while you're awake." },
      { id: "fatigue", severity: "amber", name: "Too long a day", when: "Over 15 km on foot, or more than 16 hours awake." },
    ],
  },
  {
    group: "Good to know",
    rules: [
      { id: "booking_needed", severity: "tip", name: "Book ahead", when: "Overnight buses, rafting, timed entries: things that sell out." },
      { id: "backtracking", severity: "tip", name: "Better order", when: "Reordering sights saves over 30 minutes, and the reordered day rehearses no worse." },
      { id: "unverified", severity: "tip", name: "Couldn't check", when: "Location, hours or price wasn't found, so the rehearsal used an estimate." },
    ],
  },
];

const STEPS = [
  {
    title: "Read the plan",
    body: "A language model turns a chat transcript, a list or a PDF into days, stops, times and legs. Every stop keeps the sentence it came from, so you can check the reading.",
  },
  {
    title: "Look up the world",
    body: "Places and opening hours from OpenStreetMap, driving routes from OSRM, sun times for that date and place, the hourly forecast from Open-Meteo. All of it is saved with the plan, so the same plan always rehearses the same way.",
  },
  {
    title: "Play it minute by minute",
    body: "A simulator walks the trip: each arrival is the departure plus the routed time, scaled for the kind of road, plus a buffer for the way you travel. Thirteen rules read what happened. No language model is involved here.",
  },
  {
    title: "Fix what breaks",
    body: "For each problem the engine tries small changes: move a time, reorder, swap, drop, change how you travel. Every candidate is rehearsed again and kept only if the problem is gone and nothing new breaks.",
  },
];

const ROADS = [
  ["Highway", "1.05×"],
  ["City", "1.15×, 1.3× at rush hour"],
  ["Village", "1.2×"],
  ["Ghat", "1.6×"],
  ["Hill", "1.8×"],
];

function Term({ severity, weight, noun }: { severity: Severity; weight: number; noun: string }) {
  const s = SEVERITY[severity];
  return (
    <span className="inline-flex items-baseline gap-2 whitespace-nowrap">
      <span className="text-ink-3">−</span>
      <span className="tabular-nums">{weight}</span>
      <span className={`inline-flex items-center gap-1.5 font-sans text-base font-medium sm:text-lg ${s.text}`}>
        <s.Icon aria-hidden className="size-5 self-center" strokeWidth={2.2} />
        {noun}
      </span>
    </span>
  );
}

export function How() {
  return (
    <div className="mx-auto max-w-5xl px-4 pb-28 pt-10 sm:px-8">
      <h1 className="display max-w-3xl text-[2.6rem] font-medium leading-[1.02] sm:text-6xl">How a rehearsal works</h1>
      <p className="mt-6 max-w-2xl text-lg leading-relaxed text-ink-2">
        A chatbot writes a plan from what sounds right. A rehearsal checks it against what is true: the roads, the opening hours, the sun, the forecast and your
        money, one minute at a time.
      </p>

      <section aria-labelledby="steps" className="mt-16 border-t border-line pt-8">
        <h2 id="steps" className="display text-3xl font-medium">
          Four steps
        </h2>
        <ol className="mt-6 grid gap-x-10 gap-y-8 md:grid-cols-2">
          {STEPS.map((s, i) => (
            <li key={s.title} className="grid grid-cols-[2.5rem_minmax(0,1fr)]">
              <span className="display text-3xl font-medium leading-none text-route">{i + 1}</span>
              <div>
                <h3 className="font-medium">{s.title}</h3>
                <p className="mt-1.5 leading-relaxed text-ink-2">{s.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="score" className="mt-16 border-t border-line pt-8">
        <h2 id="score" className="display text-3xl font-medium">
          The Reality Score
        </h2>
        <p className="mt-3 max-w-2xl leading-relaxed text-ink-2">Every plan starts at 100. Each problem costs points by how badly it hurts the trip, and the score stops at 0.</p>
        <p className="display mt-8 flex flex-wrap items-baseline gap-x-5 gap-y-3 text-4xl font-medium sm:text-5xl" aria-label="Score equals 100, minus 25 for each thing that breaks, minus 8 for each tight spot, minus 2 for each tip">
          <span className="tabular-nums">100</span>
          <Term severity="red" weight={25} noun="each break" />
          <Term severity="amber" weight={8} noun="each tight spot" />
          <Term severity="tip" weight={2} noun="each tip" />
        </p>
        <p className="mt-6 max-w-2xl text-sm leading-relaxed text-ink-3">
          Next to the score you'll see how much of it is verified: the share of stops whose location, opening hours and price came from a source rather than an estimate.
        </p>
      </section>

      <section aria-labelledby="rules" className="mt-16 border-t border-line pt-8">
        <h2 id="rules" className="display text-3xl font-medium">
          What it checks
        </h2>
        <div className="mt-6 space-y-8">
          {RULES.map((g) => (
            <div key={g.group} className="grid gap-x-8 gap-y-2 md:grid-cols-[11rem_minmax(0,1fr)]">
              <h3 className="display text-xl font-medium text-ink-2">{g.group}</h3>
              <ul className="divide-y divide-line border-y border-line">
                {g.rules.map((r) => (
                  <li key={r.id} className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-2 py-3 sm:grid-cols-[1.5rem_13rem_minmax(0,1fr)]">
                    <SeverityMark severity={r.severity} className="mt-0.5" />
                    <span className="font-medium">{r.name}</span>
                    <span className="col-start-2 text-ink-2 sm:col-start-3">{r.when}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="roads" className="mt-16 grid gap-10 border-t border-line pt-8 md:grid-cols-2">
        <div>
          <h2 id="roads" className="display text-3xl font-medium">
            Why the ghat road takes 2 h 10
          </h2>
          <p className="mt-3 leading-relaxed text-ink-2">
            Map routing assumes you drive at the limit. Mountain switchbacks, village lanes and city traffic don't allow it, so each leg is scaled by its kind of road, then
            given a buffer for getting going: 10 minutes for a cab, 20 for a bus, 90 for a flight.
          </p>
        </div>
        <dl className="self-end divide-y divide-line border-y border-line">
          {ROADS.map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between py-2.5">
              <dt>{k}</dt>
              <dd className="tabular text-sm text-ink-2">{v}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section aria-labelledby="bench" className="mt-16 border-t border-line pt-8">
        <h2 id="bench" className="display text-3xl font-medium">
          How well it works
        </h2>
        <dl className="mt-6 grid grid-cols-2 gap-x-8 gap-y-6 md:grid-cols-4">
          {[
            ["100%", "of labelled problems found"],
            ["86%", "of flags were real problems; the rest were reorder tips nobody labelled"],
            ["4 of 4", "plans with a breaking problem cleared by Fix all"],
            ["1.6 ms", "to rehearse a three-day trip"],
          ].map(([n, l]) => (
            <div key={l}>
              <dt className="sr-only">{l}</dt>
              <dd>
                <span className="display block text-4xl font-medium tabular-nums">{n}</span>
                <span className="mt-1 block text-sm leading-snug text-ink-2">{l}</span>
              </dd>
            </div>
          ))}
        </dl>
        <p className="mt-6 max-w-2xl text-sm leading-relaxed text-ink-3">
          Measured on a development set of 5 plans and 19 problems, labelled by the person who wrote the rules. That shows it catches what it was built to catch, not how
          it does on plans it hasn't seen. A set labelled by other people is next.
        </p>
      </section>

      <div className="mt-16 flex flex-wrap items-center gap-4 border-t border-line pt-8">
        <Link to="/" className="inline-flex items-center gap-2 rounded-xl bg-ink px-5 py-3 font-medium text-white hover:bg-ink-2">
          <Play className="size-4" fill="currentColor" /> Rehearse a plan
        </Link>
        <span className="text-sm text-ink-3">Paste one in, or watch a sample break.</span>
      </div>
    </div>
  );
}
