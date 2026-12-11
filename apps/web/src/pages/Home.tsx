import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FileText, FileUp, Loader2, Play, X } from "lucide-react";
import clsx from "clsx";
import { api, rememberPlan } from "../lib/api";
import { ScoreStamp, SeverityMark } from "../components/Severity";
import { SkyWindow } from "../components/SkyWindow";
import { Reveal, Skeleton } from "../components/ui";
import type { Sample } from "../lib/types";
import { HeroRehearsal } from "../components/HeroRehearsal";

const PLACEHOLDER = `Day 1 (Saturday 12 Dec)
- 9:00 AM: Gokarna Main Beach
- 3:10 PM: Mahabaleshwar Temple (1 hour)
- Sunset at Om Beach

or just: 3 days in Hampi with 4 friends, ₹4k each`;

// ?sky=dawn|day|dusk|night previews another time of day; otherwise it's the sky outside now.
const SKY_PREVIEW = ((p) =>
  p === "dawn" || p === "day" || p === "dusk" || p === "night" ? p : undefined)(
  new URLSearchParams(window.location.search).get("sky"),
);

const EXAMPLES = [
  {
    label: "3 days in Hampi",
    text: "3 days in Hampi from Bengaluru with 4 friends, ₹4k each",
  },
  {
    label: "Pondicherry weekend",
    text: "Weekend in Pondicherry and Auroville from Chennai, 2 of us, beaches and cafés",
  },
  {
    label: "Rishikesh from Delhi",
    text: "2 days in Rishikesh from Delhi, 3 people: rafting, Lakshman Jhula and the Ganga Aarti",
  },
  {
    label: "A day-by-day list",
    text: `Day 1 (Saturday 12 Dec)
- 6:00 AM: Leave Pune by cab
- 11:30 AM: Gokarna Main Beach
- 3:10 PM: Mahabaleshwar Temple (1 hour)
- Sunset at Om Beach
- Dinner at Namaste Cafe

Day 2 (Sunday 13 Dec)
- 8:00 AM: Yana Caves
- 1:00 PM: Lunch in Kumta
- 6:00 PM: Back to Pune`,
  },
];

const fileSize = (n: number) =>
  n < 1024 * 1024
    ? `${Math.max(1, Math.round(n / 1024))} KB`
    : `${(n / 1024 / 1024).toFixed(1)} MB`;

export function Home() {
  const nav = useNavigate();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const [picked, setPicked] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const choose = (f?: File) => {
    if (!f) return;
    if (!/\.(pdf|txt|md)$/i.test(f.name))
      return setError(
        "That file type can't be read. Use a PDF, .txt or .md file.",
      );
    setError(null);
    setPicked(f);
  };
  const samples = useQuery({ queryKey: ["samples"], queryFn: api.samples });
  const start = useMutation({
    mutationFn: async (arg: { text?: string; file?: File; sample?: string }) =>
      arg.file
        ? api.uploadPlan(arg.file)
        : arg.sample
          ? api.createPlan({ type: "sample", sample: arg.sample })
          : api.createPlan({ type: "text", text: arg.text }),
    onSuccess: (d, arg) => {
      rememberPlan(d.id, d.edit_token);
      nav(arg.sample ? `/p/${d.id}/rehearsal` : `/p/${d.id}`);
    },
    onError: (e: Error) => setError(e.message),
  });
  const pending = start.isPending ? start.variables : undefined;

  return (
    <div className="mx-auto max-w-6xl px-3 pb-20 sm:px-6">
      <SkyWindow phase={SKY_PREVIEW}>
        <div className="px-6 pb-[clamp(13rem,32vw,21rem)] pt-24 sm:px-12 sm:pb-[clamp(16rem,34vw,25rem)] sm:pt-16">
          <h1 className="display max-w-3xl text-[2.7rem] font-semibold leading-[1.02] sm:text-7xl">
            Rehearse the trip before you take it.
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed opacity-85">
            Paste the plan a chatbot gave you, or describe the trip in a line.
            We play it minute by minute against opening hours, real roads, the
            sunset and the weather, and show you where it breaks before your
            weekend does.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <a
              href="#yours"
              className="btn btn-primary btn-lg outline-none focus-visible:ring-4 focus-visible:ring-white/80"
            >
              Paste your plan
            </a>
            <button
              type="button"
              onClick={() => start.mutate({ sample: "gokarna" })}
              disabled={start.isPending}
              className="btn btn-lg bg-white/85 font-medium text-ink shadow-[var(--shadow-soft)] outline-none backdrop-blur hover:bg-white hover:shadow-[var(--shadow-lift)] focus-visible:ring-4 focus-visible:ring-white/80"
            >
              {pending?.sample === "gokarna" ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Play className="size-4" fill="currentColor" />
              )}
              Watch a Gokarna weekend break
            </button>
          </div>
        </div>
      </SkyWindow>

      <section className="relative z-10 mx-auto -mt-14 max-w-5xl rounded-[1.75rem] bg-card p-5 shadow-[0_24px_60px_-28px_rgb(26_34_56/0.45)] ring-1 ring-line sm:-mt-20 sm:p-8">
        <HeroRehearsal
          onTry={() => start.mutate({ sample: "gokarna" })}
          trying={pending?.sample === "gokarna"}
        />
      </section>

      <section aria-labelledby="samples" className="mt-24">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <h2 id="samples" className="h-section">
            Weekends that look fine on paper
          </h2>
          <p className="max-w-sm text-ink-2">
            Real-looking plans with real problems in them. Pick one and watch it
            play out.
          </p>
        </div>
        <ul className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {samples.data?.map((s, i) => (
            <Reveal
              as="li"
              key={s.id}
              delay={i * 70}
              className={clsx(i === 0 && "sm:col-span-2")}
            >
              <Postcard
                s={s}
                featured={i === 0}
                busy={pending?.sample === s.id}
                disabled={start.isPending}
                onPick={() => start.mutate({ sample: s.id })}
              />
            </Reveal>
          ))}
          {samples.isLoading &&
            [0, 1, 2, 3, 4].map((i) => (
              <li key={i} className={clsx(i === 0 && "sm:col-span-2")}>
                <Skeleton className="aspect-[4/3] rounded-[var(--radius-card)] sm:aspect-auto sm:h-72" />
              </li>
            ))}
          {samples.isError && (
            <li className="text-sm text-red">
              Can't reach the server. Start it with: uvicorn
              services.api.main:app
            </li>
          )}
        </ul>
      </section>

      <div className="route-rule mx-auto mt-24 max-w-3xl" aria-hidden />

      <section
        id="yours"
        aria-labelledby="yours-h"
        className="mx-auto mt-16 max-w-3xl scroll-mt-24"
      >
        <Reveal>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setError(null);
              if (picked) return start.mutate({ file: picked });
              if (text.trim().length < 8)
                return setError(
                  "Write a destination and how many days, or paste a plan.",
                );
              start.mutate({ text });
            }}
          >
            <h2 id="yours-h" className="h-section">
              Now rehearse yours
            </h2>
            <p className="mt-2 text-ink-2">
              Any format works: a chat transcript, a day-by-day list, a PDF
              itinerary, or one line about the trip.
            </p>
            <div className="mt-5 flex flex-wrap items-center gap-2">
              <span className="text-sm text-ink-3">Try:</span>
              {EXAMPLES.map((ex) => (
                <button
                  key={ex.label}
                  type="button"
                  onClick={() => {
                    setText(ex.text);
                    setPicked(null);
                    setError(null);
                    area.current?.focus();
                  }}
                  className="btn btn-sm btn-quiet font-medium"
                >
                  {ex.label}
                </button>
              ))}
            </div>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                choose(e.dataTransfer.files?.[0]);
              }}
              className={clsx(
                "relative mt-4 overflow-hidden rounded-[var(--radius-card)] bg-card shadow-[var(--shadow-card)] ring-1 transition-[box-shadow] duration-200 focus-within:shadow-[var(--shadow-lift)] focus-within:ring-2 focus-within:ring-route",
                dragging ? "ring-2 ring-route" : "ring-line",
              )}
            >
              <label htmlFor="plan" className="sr-only">
                Your plan or trip idea
              </label>
              <textarea
                ref={area}
                id="plan"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={PLACEHOLDER}
                rows={9}
                disabled={Boolean(picked)}
                className="block w-full resize-y bg-transparent px-6 pb-3 pt-6 font-sans text-base leading-relaxed text-ink placeholder:text-ink-3 focus:outline-none disabled:opacity-40"
              />
              {dragging && (
                <div className="pointer-events-none absolute inset-0 grid place-items-center bg-route-wash/90 text-route">
                  <span className="flex items-center gap-2 font-semibold">
                    <FileUp className="size-5" /> Drop the PDF or text file
                  </span>
                </div>
              )}
              <div className="flex flex-wrap items-center gap-2 border-t border-line/70 bg-paper/70 px-3 py-3">
                {picked ? (
                  <span className="inline-flex min-w-0 max-w-full items-center gap-2.5 rounded-full bg-card py-1.5 pl-3 pr-1.5 text-sm shadow-[var(--shadow-soft)] ring-1 ring-line">
                    <FileText className="size-4 shrink-0 text-route" />
                    <span className="min-w-0 truncate font-medium">
                      {picked.name}
                    </span>
                    <span className="shrink-0 text-ink-3">
                      {fileSize(picked.size)}
                    </span>
                    <button
                      type="button"
                      onClick={() => setPicked(null)}
                      disabled={start.isPending}
                      aria-label={`Remove ${picked.name}`}
                      className="rounded-full p-1 text-ink-3 hover:bg-paper-2 hover:text-ink"
                    >
                      <X className="size-4" />
                    </button>
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => file.current?.click()}
                    className="btn btn-sm btn-ghost"
                  >
                    <FileUp className="size-4" /> Upload a PDF or text file
                    <span className="hidden font-normal text-ink-3 sm:inline">
                      or drop it here
                    </span>
                  </button>
                )}
                <input
                  ref={file}
                  type="file"
                  accept=".pdf,.txt,.md,application/pdf,text/plain"
                  className="hidden"
                  onChange={(e) => {
                    choose(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <button
                  type="submit"
                  disabled={start.isPending}
                  className="btn btn-primary btn-lg ml-auto"
                >
                  {pending && !pending.sample ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <Play className="size-4" fill="currentColor" />
                  )}
                  {pending && !pending.sample
                    ? pending.file
                      ? "Uploading"
                      : "Sending"
                    : "Rehearse it"}
                </button>
              </div>
            </div>
            <div aria-live="polite" className="mt-3 min-h-5 text-sm">
              {error ? (
                <p role="alert" className="text-red">
                  {error}
                </p>
              ) : pending && !pending.sample ? (
                <p className="text-ink-2">
                  Sending your plan. The next page shows it being read, stop by
                  stop.
                </p>
              ) : null}
            </div>
          </form>
        </Reveal>
      </section>

      <footer className="mx-auto mt-24 max-w-3xl text-xs leading-relaxed text-ink-3">
        Roads from OpenStreetMap and OSRM, weather from Open-Meteo, sun times
        from NOAA's equations. Every problem shows its evidence.
        {samples.data?.some((s) => s.photo) && (
          <>
            {" "}
            Postcard photos from Wikimedia Commons:{" "}
            {samples.data
              .filter((s) => s.photo)
              .map((s, i, all) => (
                <span key={s.id}>
                  <a
                    href={s.photo!.page}
                    target="_blank"
                    rel="noreferrer"
                    className="underline underline-offset-2 hover:text-ink"
                  >
                    {s.photo!.of}
                  </a>
                  {i < all.length - 1 ? ", " : "."}
                </span>
              ))}
          </>
        )}
      </footer>
    </div>
  );
}

function Postcard({
  s,
  featured,
  busy,
  disabled,
  onPick,
}: {
  s: Sample;
  featured: boolean;
  busy: boolean;
  disabled: boolean;
  onPick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onPick}
      disabled={disabled}
      aria-label={`Watch the ${s.destination} plan play out: ${s.days} ${s.days === 1 ? "day" : "days"}, Reality Score ${s.score}`}
      className="card card-hover group flex h-full w-full flex-col overflow-hidden text-left disabled:opacity-70"
    >
      <span
        className={clsx(
          "relative block overflow-hidden bg-paper-2",
          featured
            ? "aspect-[4/3] sm:aspect-[2.1/1]"
            : "aspect-[4/3] sm:aspect-auto sm:min-h-56 sm:flex-1",
        )}
      >
        {s.photo && (
          <img
            src={s.photo.image}
            alt={s.photo.of}
            loading="lazy"
            className="absolute inset-0 size-full object-cover transition-transform duration-[1.2s] ease-[var(--ease-soft)] group-hover:scale-[1.06]"
          />
        )}
        <span className="absolute inset-0 bg-gradient-to-t from-[#1a2238]/85 via-[#1a2238]/15 to-transparent" />
        <span className="absolute right-3 top-3">
          <span className="block transition-transform duration-300 ease-[var(--ease-spring)] group-hover:rotate-[-4deg] group-hover:scale-105">
            <ScoreStamp score={s.score} size="sm" tilt={4} />
          </span>
        </span>
        <span className="absolute inset-x-5 bottom-4 text-white">
          <span
            className={clsx(
              "display block font-semibold leading-none",
              featured ? "text-4xl sm:text-5xl" : "text-3xl",
            )}
          >
            {s.destination}
          </span>
          <span className="mt-1.5 block text-sm opacity-90">
            {s.days} {s.days === 1 ? "day" : "days"} from{" "}
            {s.origin ?? "the city"}, {s.party_size}{" "}
            {s.party_size === 1 ? "person" : "people"}
          </span>
        </span>
      </span>
      <span className="flex flex-wrap items-center gap-2 px-4 py-3.5 text-sm">
        {s.counts.red > 0 && (
          <span className="badge badge-red">
            <SeverityMark severity="red" className="[&_svg]:size-3.5" />{" "}
            {s.counts.red} will break
          </span>
        )}
        {s.counts.amber > 0 && (
          <span className="badge badge-amber">
            <SeverityMark severity="amber" className="[&_svg]:size-3.5" />{" "}
            {s.counts.amber} tight
          </span>
        )}
        {!s.counts.red && !s.counts.amber && (
          <span className="badge badge-route">Nothing breaks</span>
        )}
        <span className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-paper px-3 py-1.5 font-semibold text-ink-2 transition-colors duration-200 group-hover:bg-marigold group-hover:text-ink">
          {busy ? (
            <Loader2 className="size-4 animate-spin" />
          ) : (
            <Play className="size-3.5" fill="currentColor" />
          )}{" "}
          Watch it
        </span>
      </span>
    </button>
  );
}
