import { Lightbulb, OctagonAlert, TriangleAlert } from "lucide-react";
import clsx from "clsx";
import type { Severity } from "../lib/types";

export const SEVERITY = {
  red: { label: "Breaks", Icon: OctagonAlert, text: "text-red", wash: "bg-red-wash", ring: "border-red/40", hex: [200, 55, 45] },
  amber: { label: "Tight", Icon: TriangleAlert, text: "text-amber", wash: "bg-amber-wash", ring: "border-amber/40", hex: [214, 150, 20] },
  tip: { label: "Tip", Icon: Lightbulb, text: "text-tip", wash: "bg-tip-wash", ring: "border-tip/30", hex: [79, 97, 112] },
} as const;

export function SeverityMark({ severity, className, withLabel = false }: { severity: Severity; className?: string; withLabel?: boolean }) {
  const s = SEVERITY[severity];
  return (
    <span className={clsx("inline-flex items-center gap-1.5", s.text, className)}>
      <s.Icon aria-hidden className="size-4 shrink-0" strokeWidth={2.2} />
      {withLabel ? <span className="text-sm font-medium">{s.label}</span> : <span className="sr-only">{s.label}</span>}
    </span>
  );
}

export function Counts({ counts }: { counts: Record<Severity, number> }) {
  return (
    <span className="inline-flex items-center gap-3 text-sm">
      {(["red", "amber", "tip"] as const).map((k) => (
        <span key={k} className={clsx("inline-flex items-center gap-1", SEVERITY[k].text)} title={`${counts[k]} ${SEVERITY[k].label.toLowerCase()}`}>
          <SeverityMark severity={k} />
          <span className="tabular">{counts[k]}</span>
        </span>
      ))}
    </span>
  );
}

export function ScoreDial({ score, size = "md" }: { score: number; size?: "md" | "lg" }) {
  const tone = score >= 85 ? "text-route" : score >= 50 ? "text-amber" : "text-red";
  return (
    <span className={clsx("display font-semibold leading-none", tone, size === "lg" ? "text-6xl" : "text-3xl")}>
      {score}
      <span className="sr-only"> out of 100</span>
    </span>
  );
}
