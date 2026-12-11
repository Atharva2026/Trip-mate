import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ElementType,
  type ReactNode,
} from "react";
import clsx from "clsx";
import type { Severity } from "../lib/types";
import { SEVERITY } from "./Severity";
import { scoreTone, useTween } from "./ScoreBreakdown";

/** Fades and rises into view the first time it scrolls on screen. */
export function Reveal({
  children,
  className,
  delay = 0,
  as: Tag = "div",
}: {
  children: ReactNode;
  className?: string;
  delay?: number;
  as?: ElementType;
}) {
  const ref = useRef<HTMLElement>(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!("IntersectionObserver" in window)) {
      setInView(true);
      return;
    }
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.isIntersecting) {
          setInView(true);
          io.disconnect();
        }
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.08 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <Tag
      ref={ref}
      className={clsx("reveal", inView && "is-in", className)}
      style={
        delay ? ({ transitionDelay: `${delay}ms` } as CSSProperties) : undefined
      }
    >
      {children}
    </Tag>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden className={clsx("skeleton block", className)} />;
}

const BADGE: Record<Severity, string> = {
  red: "badge-red",
  amber: "badge-amber",
  tip: "badge-tip",
};

/** Severity as a pill: icon and word together, never colour alone. */
export function SeverityBadge({
  severity,
  className,
}: {
  severity: Severity;
  className?: string;
}) {
  const s = SEVERITY[severity];
  return (
    <span className={clsx("badge", BADGE[severity], className)}>
      <s.Icon aria-hidden className="size-3.5" strokeWidth={2.4} />
      {s.label}
    </span>
  );
}

const RING: Record<string, string> = {
  "text-route": "var(--color-route)",
  "text-amber": "var(--color-marigold)",
  "text-red": "var(--color-red)",
};

/** The Reality Score as a ring that fills to the score, counting up as it goes. */
export function ScoreRing({
  score,
  size = 72,
  label,
  delay = 0,
}: {
  score: number;
  size?: number;
  label?: string;
  delay?: number;
}) {
  const [target, setTarget] = useState(delay ? 0 : score);
  useEffect(() => {
    if (!delay) {
      setTarget(score);
      return;
    }
    const h = window.setTimeout(() => setTarget(score), delay);
    return () => window.clearTimeout(h);
  }, [score, delay]);
  const shown = useTween(target, 900);
  const tone = scoreTone(score);
  const stroke = Math.max(5, size / 11);
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <span className="inline-flex flex-col items-center gap-1">
      <span
        className="relative inline-grid place-items-center"
        style={{ width: size, height: size }}
      >
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="-rotate-90"
          aria-hidden
        >
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="var(--color-paper-2)"
            strokeWidth={stroke}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke={RING[tone]}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={c}
            strokeDashoffset={c * (1 - Math.max(0, Math.min(100, shown)) / 100)}
          />
        </svg>
        <span
          className={clsx(
            "display absolute font-semibold leading-none tabular-nums",
            tone,
          )}
          style={{ fontSize: size * 0.36 }}
        >
          {shown}
          <span className="sr-only"> out of 100</span>
        </span>
      </span>
      {label && <span className="text-xs font-medium text-ink-2">{label}</span>}
    </span>
  );
}

/** A bar that grows from zero to its value the first time it is drawn. */
export function GrowBar({
  value,
  className,
  barClass,
  label,
}: {
  value: number;
  className?: string;
  barClass: string;
  label?: string;
}) {
  const [w, setW] = useState(0);
  useEffect(() => {
    const h = requestAnimationFrame(() => setW(value));
    return () => cancelAnimationFrame(h);
  }, [value]);
  return (
    <span
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={clsx(
        "block h-2 overflow-hidden rounded-full bg-paper-2",
        className,
      )}
    >
      <span
        className={clsx(
          "block h-full rounded-full transition-[width] duration-700 ease-[var(--ease-soft)]",
          barClass,
        )}
        style={{ width: `${Math.max(0, Math.min(100, w))}%` }}
      />
    </span>
  );
}
