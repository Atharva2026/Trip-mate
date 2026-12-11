import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronLeft, Clock, Crosshair, Loader2 } from "lucide-react";
import clsx from "clsx";
import { api, type LiveResult } from "../lib/api";
import { fmtClock, fmtMinutes } from "../lib/format";
import { SeverityMark } from "../components/Severity";
import { LoadFailed } from "./NotFound";

export function Live() {
  const { id = "" } = useParams();
  const plan = useQuery({
    queryKey: ["plan", id],
    queryFn: () => api.plan(id),
  });
  const [manual, setManual] = useState(false);
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [at, setAt] = useState("");
  const [geoError, setGeoError] = useState<string | null>(null);
  const check = useMutation({
    mutationFn: (b: { lat: number; lon: number; at?: string }) =>
      api.checkin(id, b),
  });
  const here = () => {
    setGeoError(null);
    if (manual) {
      if (!lat || !lon) return setGeoError("Enter a latitude and longitude.");
      return check.mutate({
        lat: Number(lat),
        lon: Number(lon),
        at: at || undefined,
      });
    }
    if (!navigator.geolocation)
      return setGeoError(
        "This browser can't share your location. Enter it by hand instead.",
      );
    navigator.geolocation.getCurrentPosition(
      (p) => check.mutate({ lat: p.coords.latitude, lon: p.coords.longitude }),
      () =>
        setGeoError(
          "Location permission was refused. Allow it, or enter your position by hand.",
        ),
      { enableHighAccuracy: true, timeout: 15000 },
    );
  };
  const r: LiveResult | undefined = check.data;
  if (plan.isError) return <LoadFailed error={plan.error} />;
  return (
    <div className="mx-auto flex min-h-[80dvh] max-w-md flex-col px-4 pt-4">
      <Link
        to={`/p/${id}`}
        className="inline-flex items-center gap-1 text-sm text-ink-2"
      >
        <ChevronLeft className="size-4" />{" "}
        {plan.data?.doc?.title ?? "Back to the plan"}
      </Link>
      <h1 className="display mt-4 text-4xl font-medium">Live mode</h1>
      <p className="mt-1 text-ink-2">
        Check in wherever you are. The rest of today is rehearsed again from
        here, and fixes are tested before you see them.
      </p>
      <button
        type="button"
        onClick={here}
        disabled={check.isPending}
        className="mt-8 inline-flex items-center justify-center gap-3 rounded-2xl bg-route px-6 py-5 text-lg font-medium text-white hover:bg-route/90 disabled:opacity-60"
      >
        {check.isPending ? (
          <Loader2 className="size-6 animate-spin" />
        ) : (
          <Crosshair className="size-6" />
        )}
        I'm here
      </button>
      <label className="mt-3 inline-flex items-center gap-2 text-sm text-ink-2">
        <input
          type="checkbox"
          checked={manual}
          onChange={(e) => setManual(e.target.checked)}
          className="accent-route"
        />
        Enter position and time by hand
      </label>
      {manual && (
        <div className="mt-2 grid grid-cols-2 gap-2 text-sm">
          <input
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            placeholder="Latitude"
            inputMode="decimal"
            className="rounded-lg border border-line bg-card px-3 py-2"
            aria-label="Latitude"
          />
          <input
            value={lon}
            onChange={(e) => setLon(e.target.value)}
            placeholder="Longitude"
            inputMode="decimal"
            className="rounded-lg border border-line bg-card px-3 py-2"
            aria-label="Longitude"
          />
          <input
            type="datetime-local"
            value={at}
            onChange={(e) => setAt(e.target.value)}
            className="col-span-2 rounded-lg border border-line bg-card px-3 py-2"
            aria-label="Time"
          />
        </div>
      )}
      {(geoError || check.isError) && (
        <p role="alert" className="mt-4 text-sm text-red">
          {geoError ?? (check.error as Error).message}
        </p>
      )}
      {r && (
        <section className="mt-8 space-y-4" aria-live="polite">
          <p
            className={clsx(
              "display text-2xl font-medium",
              r.status === "late" ? "text-amber" : "text-ink",
            )}
          >
            {r.message}
          </p>
          {r.leave_by &&
            (() => {
              const spare = r.leave_by.spare_min ?? r.leave_by.slack_min;
              return (
                <div
                  className={clsx(
                    "rounded-2xl p-4",
                    spare <= 15 ? "bg-amber-wash" : "bg-card ring-1 ring-line",
                  )}
                >
                  <p className="flex items-center gap-2 text-sm text-ink-2">
                    <Clock className="size-4" aria-hidden />
                    {spare <= 0 ? "Leave now" : `${fmtMinutes(spare)} to spare`}
                  </p>
                  <p className="display mt-1 text-3xl font-medium">
                    Leave {r.leave_by.from ?? "here"} by{" "}
                    {fmtClock(r.leave_by.leave_by)}
                  </p>
                  <p className="mt-1 text-ink-2">
                    Any later and {r.leave_by.because.reason}.
                  </p>
                </div>
              );
            })()}
          {r.result?.breakpoints
            .filter((b) => b.severity !== "tip")
            .map((b) => (
              <div key={b.id} className="flex gap-2 text-sm">
                <SeverityMark severity={b.severity} className="mt-0.5" />
                <span>
                  <span className="font-medium">{b.title}</span>: {b.message}
                  <span className="tabular ml-1 text-ink-3">
                    {fmtClock(b.sim_time)}
                  </span>
                </span>
              </div>
            ))}
          {r.suggestions && r.suggestions.length > 0 && (
            <div className="rounded-xl bg-card p-4 ring-1 ring-line">
              <h2 className="font-medium">Suggested changes</h2>
              <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">
                {r.suggestions.map((s, i) => (
                  <li key={i}>
                    {s.summary}{" "}
                    <span className="tabular text-ink-3">
                      (score {s.score_before} to {s.score_after})
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
