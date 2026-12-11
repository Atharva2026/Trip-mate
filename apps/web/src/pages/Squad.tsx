import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CircleAlert, Copy, Link2 } from "lucide-react";
import clsx from "clsx";
import { api } from "../lib/api";
import type { Badge } from "../lib/types";
import { inr } from "../lib/format";
import { Counts, ScoreStamp } from "../components/Severity";
import { LoadFailed, PageLoading } from "./NotFound";

export function ShareButton({
  planId,
  icon,
}: {
  planId: string;
  icon?: ReactNode;
}) {
  const [url, setUrl] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const share = useMutation({
    mutationFn: () => api.share(planId),
    onSuccess: (d) => setUrl(`${location.origin}${d.path}`),
  });
  if (url)
    return (
      <span className="inline-flex items-center gap-2 rounded-full bg-card px-3.5 py-2 text-sm shadow-[var(--shadow-soft)] ring-1 ring-line">
        <Link2 className="size-4 text-route" />
        <span className="max-w-56 truncate">{url}</span>
        <button
          type="button"
          onClick={() =>
            navigator.clipboard.writeText(url).then(() => setCopied(true))
          }
          className="inline-flex items-center gap-1 text-route"
        >
          {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </span>
    );
  return (
    <button
      type="button"
      onClick={() => share.mutate()}
      className="btn btn-ghost"
    >
      {icon}
      {share.isPending ? "Making a link" : "Invite your squad"}
    </button>
  );
}

const FIT: Record<Badge["overall"], { label: string; cls: string }> = {
  fits: { label: "Fits", cls: "bg-route/10 text-route" },
  tight: { label: "Tight", cls: "bg-amber-wash text-amber" },
  clash: { label: "Clashes", cls: "bg-red-wash text-red" },
};

function BadgeView({ b }: { b: Badge }) {
  const f = FIT[b.overall];
  return (
    <div className="space-y-1.5 text-sm">
      <span
        className={clsx(
          "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium",
          f.cls,
        )}
      >
        {b.overall === "fits" ? (
          <Check className="size-3.5" />
        ) : (
          <CircleAlert className="size-3.5" />
        )}
        {f.label}
      </span>
      <ul className="text-ink-2">
        {b.budget !== "unknown" && (
          <li>
            Budget:{" "}
            {b.budget === "fits"
              ? "fits"
              : b.budget === "tight"
                ? "tight"
                : "over"}
          </li>
        )}
        {b.must_dos.map((m) => (
          <li key={m.text}>
            {m.met ? "Has" : "Missing"} {m.text}
          </li>
        ))}
        {b.vetoes.map((v) => (
          <li key={v.text}>
            {v.conflict ? "Includes" : "Avoids"} {v.text}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Squad() {
  const { token = "" } = useParams();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["share", token],
    queryFn: () => api.shared(token),
  });
  const [name, setName] = useState("");
  const [cap, setCap] = useState("");
  const [must, setMust] = useState("");
  const [veto, setVeto] = useState("");
  const join = useMutation({
    mutationFn: () =>
      api.join(token, {
        name,
        budget_cap: cap ? Number(cap) : null,
        must_dos: must
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        vetoes: veto
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["share", token] }),
  });
  if (q.isLoading) return <PageLoading label="Opening the shared trip" />;
  if (q.isError || !q.data) return <LoadFailed error={q.error} what="shared trip" />;
  const { plan, rehearsal, squad } = q.data;
  return (
    <div className="mx-auto max-w-3xl px-4 pb-20 pt-8 sm:px-8">
      <p className="text-ink-2">You're invited to</p>
      <h1 className="display mt-1 text-5xl font-medium leading-[1.05]">
        {plan.doc?.title ?? plan.title}
      </h1>
      {rehearsal && (
        <div className="mt-4 flex flex-wrap items-center gap-4">
          <ScoreStamp score={rehearsal.score} size="sm" tilt={-3} />
          <Counts counts={rehearsal.counts} />
          <Link to={`/s/${token}/rehearsal`} className="text-route underline">
            Watch the rehearsal
          </Link>
        </div>
      )}
      {plan.summary && <p className="mt-3 text-ink-2">{plan.summary}</p>}

      <section className="mt-10" aria-labelledby="squad">
        <h2 id="squad" className="display text-2xl font-medium">
          Squad
        </h2>
        <p className="mt-1 text-sm text-ink-2">
          Everyone sees whether the plan fits each person. Nobody sees anyone
          else's budget.
        </p>
        <ul className="mt-4 divide-y divide-line border-y border-line">
          {squad.map((m) => (
            <li
              key={m.id}
              className="flex items-start justify-between gap-4 py-3"
            >
              <span className="font-medium">{m.name}</span>
              {m.badge && <BadgeView b={m.badge} />}
            </li>
          ))}
          {!squad.length && (
            <li className="py-3 text-sm text-ink-3">Nobody has joined yet.</li>
          )}
        </ul>
      </section>

      <section className="mt-10 max-w-md" aria-labelledby="join">
        <h2 id="join" className="display text-2xl font-medium">
          Check whether it fits you
        </h2>
        {join.data ? (
          <div className="mt-4 space-y-3 rounded-xl bg-card p-4 ring-1 ring-line">
            <BadgeView b={join.data.badge} />
            <p className="text-sm text-ink-2">
              Only you see this: the trip costs about{" "}
              {inr(join.data.private.spend_pp)} per person
              {join.data.private.budget_cap
                ? `, against your ${inr(join.data.private.budget_cap)}`
                : ""}
              {join.data.private.over_by
                ? `, ${inr(join.data.private.over_by)} over`
                : ""}
              .
            </p>
          </div>
        ) : (
          <form
            className="mt-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim()) join.mutate();
            }}
          >
            {[
              {
                id: "n",
                label: "Your name",
                value: name,
                set: setName,
                type: "text",
                req: true,
              },
              {
                id: "c",
                label: "Most you can spend, per person (private)",
                value: cap,
                set: setCap,
                type: "number",
              },
              {
                id: "m",
                label: "Must do (comma separated)",
                value: must,
                set: setMust,
                type: "text",
                ph: "Om Beach, sunset",
              },
              {
                id: "v",
                label: "Rather not (comma separated)",
                value: veto,
                set: setVeto,
                type: "text",
                ph: "trek, temple",
              },
            ].map((f) => (
              <label key={f.id} className="block text-sm">
                <span className="text-ink-2">{f.label}</span>
                <input
                  type={f.type}
                  required={f.req}
                  min={f.type === "number" ? 0 : undefined}
                  value={f.value}
                  placeholder={f.ph}
                  onChange={(e) => f.set(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-line bg-card px-3 py-2"
                />
              </label>
            ))}
            {join.isError && (
              <p className="text-sm text-red">
                {(join.error as Error).message}
              </p>
            )}
            <button
              type="submit"
              disabled={join.isPending}
              className="rounded-full bg-marigold px-4 py-2 font-semibold text-ink hover:bg-marigold-2 disabled:opacity-60"
            >
              {join.isPending ? "Checking" : "Join and check fit"}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
