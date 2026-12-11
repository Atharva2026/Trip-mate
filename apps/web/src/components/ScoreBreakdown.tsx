import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import clsx from "clsx";
import type { Rehearsal, Severity } from "../lib/types";
import { prefersReducedMotion } from "../lib/clock";
import { SeverityMark } from "./Severity";

export const WEIGHTS: Record<Severity, number> = { red: 25, amber: 8, tip: 2 };
const NOUN: Record<Severity, [string, string]> = {
  red: ["breaks", "break"],
  amber: ["is tight", "are tight"],
  tip: ["tip", "tips"],
};

export const scoreTone = (s: number) =>
  s >= 85 ? "text-route" : s >= 50 ? "text-amber" : "text-red";

/** Count from the last value to the new one, so a change reads as a change. */
export function useTween(value: number, ms = 650) {
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    if (prefersReducedMotion() || from.current === value) {
      from.current = value;
      setShown(value);
      return;
    }
    const a = from.current;
    const t0 = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const k = Math.min(1, (now - t0) / ms);
      const x = Math.round(a + (value - a) * (1 - Math.pow(1 - k, 3)));
      from.current = x;
      setShown(x);
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value, ms]);
  return shown;
}

function label(k: Severity, n: number) {
  if (k === "tip") return `${n} ${n === 1 ? "tip" : "tips"}`;
  return `${n} ${n === 1 ? (k === "red" ? "thing breaks" : "thing is tight") : `things ${NOUN[k][1]}`}`;
}

export function ScoreButton({ r, base }: { r: Rehearsal; base?: number }) {
  const [open, setOpen] = useState(false);
  const shown = useTween(r.score);
  const ref = useRef<HTMLDivElement>(null);
  const delta = base === undefined ? 0 : r.score - base;
  const pct = Math.round(r.confidence * 100);
  const penalty = (["red", "amber", "tip"] as const).reduce(
    (a, k) => a + r.counts[k] * WEIGHTS[k],
    0,
  );
  useEffect(() => {
    if (!open) return;
    const down = (e: PointerEvent) =>
      !ref.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", down);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", down);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="score-why"
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2.5 rounded-xl px-2 py-1 hover:bg-paper-2"
      >
        <span
          className={clsx(
            "display text-3xl font-semibold leading-none tabular-nums",
            scoreTone(r.score),
          )}
        >
          {shown}
          <span className="sr-only">
            {" "}
            out of 100. Show how the score is worked out.
          </span>
        </span>
        {delta !== 0 && (
          <span
            className={clsx(
              "rounded-full px-1.5 py-0.5 text-xs font-semibold tabular-nums",
              delta > 0 ? "bg-route/12 text-route" : "bg-red-wash text-red",
            )}
          >
            {delta > 0 ? "+" : "−"}
            {Math.abs(delta)}
          </span>
        )}
        <span className="hidden text-left text-xs leading-tight text-ink-3 sm:block">
          Reality Score
          <br />
          {pct}% of facts verified
        </span>
      </button>
      {open && (
        <div
          id="score-why"
          role="dialog"
          aria-label="How the Reality Score is worked out"
          className="absolute right-0 top-full z-40 mt-2 w-[20rem] rounded-2xl border border-line bg-card p-4 shadow-xl"
        >
          <p className="text-sm leading-relaxed text-ink-2">
            Every plan starts at 100. Each problem the rehearsal finds takes
            points off.
          </p>
          <dl className="mt-3 space-y-1.5 text-sm">
            <div className="flex justify-between">
              <dt>Start</dt>
              <dd className="tabular">100</dd>
            </div>
            {(["red", "amber", "tip"] as const).map((k) => (
              <div
                key={k}
                className={clsx(
                  "flex items-center justify-between gap-3",
                  !r.counts[k] && "text-ink-3",
                )}
              >
                <dt className="flex items-center gap-1.5">
                  <SeverityMark severity={k} />
                  {label(k, r.counts[k])}, {WEIGHTS[k]} each
                </dt>
                <dd className="tabular">−{r.counts[k] * WEIGHTS[k]}</dd>
              </div>
            ))}
            <div className="flex justify-between border-t border-line pt-2 font-medium">
              <dt>Reality Score</dt>
              <dd className={clsx("tabular", scoreTone(r.score))}>
                {r.score}
                {penalty > 100 && (
                  <span className="font-normal text-ink-3">
                    {" "}
                    (it stops at 0)
                  </span>
                )}
              </dd>
            </div>
          </dl>
          <p className="mt-3 text-xs leading-relaxed text-ink-3">
            {pct}% of stops have their location, opening hours and price checked
            against a source. The rest use estimates and say so.
          </p>
          <Link
            to="/how"
            className="mt-3 inline-block text-sm font-medium text-route underline underline-offset-2"
          >
            How the rehearsal works
          </Link>
        </div>
      )}
    </div>
  );
}
