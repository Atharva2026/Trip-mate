import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FileUp, Loader2 } from "lucide-react";
import { api, rememberPlan } from "../lib/api";
import { Counts } from "../components/Severity";
import { inr } from "../lib/format";

const PLACEHOLDER = `Paste a plan, for example:

Day 1 (Saturday 12 Dec)
- 9:00 AM: Gokarna Main Beach
- 3:10 PM: Mahabaleshwar Temple (1 hour)

or just describe it: "3 days in Hampi with 4 friends, ₹4k each"`;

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
  return (
    <div className="mx-auto max-w-5xl px-4 pb-20 sm:px-8">
      <section className="pt-10 sm:pt-16">
        <h1 className="display max-w-3xl text-4xl font-semibold leading-[1.08] sm:text-6xl">Rehearse the trip before you take it.</h1>
        <p className="mt-5 max-w-2xl text-lg leading-relaxed text-ink-2">
          Paste the plan a chatbot gave you, or describe the trip in a line. We run it minute by minute against opening hours, real roads, sunsets, weather and
          your budget, show where it breaks, and test fixes before suggesting them.
        </p>
        <form
          className="mt-8"
          onSubmit={(e) => {
            e.preventDefault();
            setError(null);
            if (text.trim().length < 8) return setError("Write a destination and how many days, or paste a plan.");
            start.mutate({ text });
          }}
        >
          <label htmlFor="plan" className="sr-only">
            Your plan or trip idea
          </label>
          <textarea
            id="plan"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={PLACEHOLDER}
            rows={9}
            className="w-full resize-y rounded-2xl border border-line bg-white p-5 font-sans text-base leading-relaxed shadow-[0_1px_0_#cfd9dd] placeholder:text-ink-3 focus:border-route focus:outline-none"
          />
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={start.isPending}
              className="inline-flex items-center gap-2 rounded-xl bg-ink px-5 py-3 font-medium text-white hover:bg-ink-2 disabled:opacity-60"
            >
              {start.isPending && <Loader2 className="size-4 animate-spin" />}
              Rehearse it
            </button>
            <button
              type="button"
              onClick={() => file.current?.click()}
              className="inline-flex items-center gap-2 rounded-xl px-4 py-3 text-ink-2 hover:bg-paper-2"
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
            {error && (
              <p role="alert" className="text-sm text-red">
                {error}
              </p>
            )}
          </div>
        </form>
      </section>

      <section className="mt-16" aria-labelledby="samples">
        <h2 id="samples" className="display text-2xl font-semibold">
          Or watch a sample break
        </h2>
        <p className="mt-1 text-ink-2">Five real-looking plans with real problems in them. Gokarna is the one to start with.</p>
        <ul className="mt-5 divide-y divide-line border-y border-line">
          {samples.data?.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center gap-x-6 gap-y-2 py-4">
              <div className="min-w-0 flex-1">
                <div className="font-medium">{s.title}</div>
                <div className="text-sm text-ink-2">
                  {s.days} {s.days === 1 ? "day" : "days"}, {s.party_size} {s.party_size === 1 ? "person" : "people"}
                  {s.origin ? ` from ${s.origin}` : ""}
                  {s.budget_pp ? `, ${inr(s.budget_pp)} each` : ""}
                </div>
              </div>
              <Counts counts={s.counts} />
              <span className="tabular w-20 text-right text-sm text-ink-2">Score {s.score}</span>
              <button
                type="button"
                onClick={() => start.mutate({ sample: s.id })}
                className="rounded-lg border border-line px-3 py-1.5 text-sm hover:border-route hover:text-route"
              >
                Rehearse {s.destination}
              </button>
            </li>
          ))}
          {samples.isLoading && <li className="py-4 text-sm text-ink-3">Loading samples</li>}
          {samples.isError && <li className="py-4 text-sm text-red">Can't reach the server. Start it with: uvicorn services.api.main:app</li>}
        </ul>
      </section>
    </div>
  );
}
