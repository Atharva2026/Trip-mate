import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FileUp, Loader2, Play } from "lucide-react";
import clsx from "clsx";
import { api, rememberPlan } from "../lib/api";
import { SeverityMark } from "../components/Severity";
import { HeroRehearsal } from "../components/HeroRehearsal";
import { inr } from "../lib/format";

const PLACEHOLDER = `Day 1 (Saturday 12 Dec)
- 9:00 AM: Gokarna Main Beach
- 3:10 PM: Mahabaleshwar Temple (1 hour)
- Sunset at Om Beach

or just: 3 days in Hampi with 4 friends, ₹4k each`;

export function Home() {
  const nav = useNavigate();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const samples = useQuery({ queryKey: ["samples"], queryFn: api.samples });
  const start = useMutation({
    mutationFn: async (arg: { text?: string; file?: File; sample?: string }) =>
      arg.file ? api.uploadPlan(arg.file) : arg.sample ? api.createPlan({ type: "sample", sample: arg.sample }) : api.createPlan({ type: "text", text: arg.text }),
    onSuccess: (d, arg) => {
      rememberPlan(d.id, d.edit_token);
      nav(arg.sample ? `/p/${d.id}/rehearsal` : `/p/${d.id}`);
    },
    onError: (e: Error) => setError(e.message),
  });
  const pending = start.isPending ? start.variables : undefined;

  return (
    <div className="mx-auto max-w-6xl px-4 pb-24 sm:px-8">
      <section className="pt-8 sm:pt-14">
        <h1 className="display max-w-4xl text-[2.75rem] font-medium leading-[1.02] sm:text-7xl">Rehearse the trip before you take it.</h1>
        <p className="mt-6 max-w-2xl text-lg leading-relaxed text-ink-2">
          Paste the plan a chatbot gave you, or describe the trip in a line. We play it minute by minute against opening hours, real roads, the sunset, the
          weather and your budget, show you where it breaks, and test every fix before we suggest it.
        </p>
        <div className="mt-12 sm:mt-14">
          <HeroRehearsal />
        </div>
      </section>

      <section className="mt-16 grid gap-12 border-t border-line pt-12 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:gap-16" aria-label="Start a rehearsal">
        <form
          aria-labelledby="yours"
          onSubmit={(e) => {
            e.preventDefault();
            setError(null);
            if (text.trim().length < 8) return setError("Write a destination and how many days, or paste a plan.");
            start.mutate({ text });
          }}
        >
          <h2 id="yours" className="display text-3xl font-medium">
            Rehearse yours
          </h2>
          <p className="mt-1.5 text-ink-2">Any format works: a chat transcript, a day-by-day list, a PDF itinerary.</p>
          <div className="mt-5 overflow-hidden rounded-2xl border border-line bg-card shadow-[0_1px_0_rgb(19_32_42/0.04),0_12px_32px_-18px_rgb(19_32_42/0.25)] focus-within:border-route">
            <label htmlFor="plan" className="sr-only">
              Your plan or trip idea
            </label>
            <textarea
              id="plan"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={PLACEHOLDER}
              rows={9}
              className="block w-full resize-y bg-transparent px-5 pb-3 pt-5 font-sans text-base leading-relaxed placeholder:text-ink-3/80 focus:outline-none"
            />
            <div className="flex flex-wrap items-center gap-2 border-t border-line/70 bg-paper/60 px-3 py-2.5">
              <button
                type="button"
                onClick={() => file.current?.click()}
                className="inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-ink-2 hover:bg-paper-2 hover:text-ink"
              >
                <FileUp className="size-4" /> Upload a PDF or text file
              </button>
              <input
                ref={file}
                type="file"
                accept=".pdf,.txt,.md,application/pdf,text/plain"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) start.mutate({ file: f });
                }}
              />
              <button
                type="submit"
                disabled={start.isPending}
                className="ml-auto inline-flex items-center gap-2 rounded-xl bg-ink px-5 py-2.5 font-medium text-white shadow-sm transition-colors hover:bg-ink-2 disabled:opacity-60"
              >
                {pending && !pending.sample ? <Loader2 className="size-4 animate-spin" /> : <Play className="size-4" fill="currentColor" />}
                Rehearse it
              </button>
            </div>
          </div>
          {error && (
            <p role="alert" className="mt-3 text-sm text-red">
              {error}
            </p>
          )}
        </form>

        <div aria-labelledby="samples">
          <h2 id="samples" className="display text-3xl font-medium">
            Or watch one break
          </h2>
          <p className="mt-1.5 text-ink-2">Real-looking plans with real problems in them.</p>
          <ul className="mt-5">
            {samples.data?.map((s) => (
              <li key={s.id} className="border-t border-line last:border-b">
                <button
                  type="button"
                  onClick={() => start.mutate({ sample: s.id })}
                  disabled={start.isPending}
                  className="group flex w-full items-center gap-4 py-4 text-left transition-colors hover:bg-card/70 disabled:opacity-60"
                >
                  <span
                    className={clsx(
                      "display w-12 shrink-0 text-right text-3xl font-medium tabular-nums",
                      s.score >= 85 ? "text-route" : s.score >= 50 ? "text-amber" : "text-red",
                    )}
                    aria-label={`Reality Score ${s.score}`}
                  >
                    {s.score}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium group-hover:text-route">{s.destination}</span>
                    <span className="block truncate text-sm text-ink-2">
                      {s.days} {s.days === 1 ? "day" : "days"}, {s.party_size} {s.party_size === 1 ? "person" : "people"}
                      {s.budget_pp ? `, ${inr(s.budget_pp)} each` : ""}
                    </span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2.5 text-sm">
                    {s.counts.red > 0 && (
                      <span className="inline-flex items-center gap-1 text-red">
                        <SeverityMark severity="red" />
                        <span className="tabular">{s.counts.red}</span>
                      </span>
                    )}
                    {s.counts.amber > 0 && (
                      <span className="inline-flex items-center gap-1 text-amber">
                        <SeverityMark severity="amber" />
                        <span className="tabular">{s.counts.amber}</span>
                      </span>
                    )}
                    {pending?.sample === s.id && <Loader2 className="size-4 animate-spin text-ink-3" />}
                  </span>
                </button>
              </li>
            ))}
            {samples.isLoading && <li className="border-t border-line py-4 text-sm text-ink-3">Loading samples</li>}
            {samples.isError && <li className="border-t border-line py-4 text-sm text-red">Can't reach the server. Start it with: uvicorn services.api.main:app</li>}
          </ul>
        </div>
      </section>

      <footer className="mt-20 text-xs text-ink-3">
        Roads from OpenStreetMap and OSRM, weather from Open-Meteo, sun times from NOAA's equations. Every problem shows its evidence.
      </footer>
    </div>
  );
}
