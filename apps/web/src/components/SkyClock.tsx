import { Moon, Sun } from "lucide-react";
import type { SunDay } from "../lib/types";
import { fmtClock, fmtDate, minutesOfDay } from "../lib/format";
import { isDark, rgb, skyAt } from "../lib/sky";

// The theater's one ornament: the sky at this minute, with the sun on its arc,
// so you can tell at a glance whether the light will still be there.
export function SkyClock({ now, sun }: { now: string; sun?: SunDay }) {
  const min = minutesOfDay(now);
  const rise = sun?.sunrise ? minutesOfDay(sun.sunrise) : 6 * 60 + 30;
  const set = sun?.sunset ? minutesOfDay(sun.sunset) : 18 * 60;
  const top = skyAt(min, rise, set);
  const low = skyAt(min < (rise + set) / 2 ? min - 25 : min + 25, rise, set);
  const up = min >= rise && min <= set;
  const k = up ? (min - rise) / (set - rise) : 0;
  const dark = isDark(top);
  const left = min < set && min > rise ? null : min <= rise ? rise - min : null;
  const toSet = up ? set - min : null;
  return (
    <div
      className="relative h-32 shrink-0 overflow-hidden rounded-2xl transition-[background] duration-700"
      style={{ background: `linear-gradient(180deg, ${rgb(top)} 0%, ${rgb(top)} 35%, ${rgb(low)} 100%)` }}
      role="img"
      aria-label={`${fmtClock(now)}, ${up ? "daylight" : "dark"}. Sunrise ${sun?.sunrise ? fmtClock(sun.sunrise) : "unknown"}, sunset ${sun?.sunset ? fmtClock(sun.sunset) : "unknown"}.`}
    >
      {/* the sun's path across the sky */}
      <svg aria-hidden viewBox="0 0 100 40" preserveAspectRatio="none" className="absolute left-[44%] right-4 top-3 h-14 overflow-visible">
        <path d="M0 38 Q50 -14 100 38" fill="none" stroke={dark ? "rgb(255 255 255 / 0.22)" : "rgb(19 32 42 / 0.16)"} strokeWidth="0.6" strokeDasharray="1.2 1.6" vectorEffect="non-scaling-stroke" />
      </svg>
      {up ? (
        <span
          aria-hidden
          className="absolute size-8 -translate-x-1/2 -translate-y-1/2 rounded-full bg-sun/30 p-1.5 shadow-[0_0_24px_8px_rgb(246_199_104/0.55)]"
          style={{ left: `calc(44% + ${k} * (56% - 1rem))`, top: `calc(0.75rem + ${(1 - Math.sin(Math.PI * k)) * 3.2}rem)` }}
        >
          <Sun className="size-5 text-white" fill="currentColor" />
        </span>
      ) : (
        <Moon aria-hidden className="absolute right-5 top-4 size-5 text-white/85" fill="currentColor" />
      )}
      <div className={`absolute bottom-3.5 left-4 ${dark ? "text-white" : "text-ink"}`}>
        <div className="tabular text-[2rem] font-semibold leading-none tracking-tight">{fmtClock(now)}</div>
        <div className="mt-1.5 text-sm opacity-80">{fmtDate(now)}</div>
      </div>
      <div className={`absolute bottom-3.5 right-4 text-right text-xs leading-relaxed ${dark ? "text-white/85" : "text-ink-2"}`}>
        {toSet !== null && toSet < 120 ? (
          <div className="font-medium">Sunset in {Math.round(toSet)} min</div>
        ) : left !== null && left < 120 ? (
          <div className="font-medium">Sunrise in {Math.round(left)} min</div>
        ) : null}
        {sun?.sunrise && <div>Sunrise {fmtClock(sun.sunrise)}</div>}
        {sun?.sunset && <div>Sunset {fmtClock(sun.sunset)}</div>}
      </div>
    </div>
  );
}
