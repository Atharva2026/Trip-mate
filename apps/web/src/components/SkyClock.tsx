import { Moon, Sun } from "lucide-react";
import type { SunDay } from "../lib/types";
import { fmtClock, fmtDate, minutesOfDay } from "../lib/format";

// Sky colours keyed to minutes from sunrise/sunset. The band is the theater's
// one ornament: it tells you at a glance whether the light will be there.
const NIGHT = [29, 43, 79];
const DAWN = [233, 137, 106];
const DAY = [142, 197, 230];
const GOLD = [242, 184, 75];

function mix(a: number[], b: number[], k: number) {
  const c = Math.max(0, Math.min(1, k));
  return a.map((x, i) => Math.round(x + (b[i] - x) * c));
}

function skyAt(min: number, rise: number, set: number) {
  if (min < rise - 45 || min > set + 45) return NIGHT;
  if (min < rise) return mix(NIGHT, DAWN, (min - (rise - 45)) / 45);
  if (min < rise + 60) return mix(DAWN, DAY, (min - rise) / 60);
  if (min < set - 75) return DAY;
  if (min < set - 15) return mix(DAY, GOLD, (min - (set - 75)) / 60);
  if (min < set + 15) return mix(GOLD, DAWN, (min - (set - 15)) / 30);
  return mix(DAWN, NIGHT, (min - (set + 15)) / 30);
}

const rgb = (c: number[]) => `rgb(${c.join(",")})`;

export function SkyClock({ now, sun }: { now: string; sun?: SunDay }) {
  const min = minutesOfDay(now);
  const rise = sun?.sunrise ? minutesOfDay(sun.sunrise) : 6 * 60 + 30;
  const set = sun?.sunset ? minutesOfDay(sun.sunset) : 18 * 60;
  const here = skyAt(min, rise, set);
  const ahead = skyAt(min + 90, rise, set);
  const up = min >= rise && min <= set;
  const k = up ? (min - rise) / (set - rise) : 0;
  const dark = here[0] + here[1] + here[2] < 330;
  return (
    <div
      className="relative h-24 shrink-0 overflow-hidden rounded-xl transition-[background] duration-700"
      style={{ background: `linear-gradient(100deg, ${rgb(here)} 0%, ${rgb(here)} 45%, ${rgb(ahead)} 100%)` }}
      role="img"
      aria-label={`${fmtClock(now)}, ${up ? "daylight" : "dark"}. Sunrise ${sun?.sunrise ? fmtClock(sun.sunrise) : "unknown"}, sunset ${sun?.sunset ? fmtClock(sun.sunset) : "unknown"}.`}
    >
      {up ? (
        <Sun
          aria-hidden
          className="absolute size-7 text-sun drop-shadow"
          fill="currentColor"
          style={{ left: `calc(${42 + k * 52}% - 14px)`, top: `${58 - Math.sin(Math.PI * k) * 44}%` }}
        />
      ) : (
        <Moon aria-hidden className="absolute right-6 top-4 size-6 text-white/80" fill="currentColor" />
      )}
      <div className={`absolute bottom-3 left-4 ${dark ? "text-white" : "text-ink"}`}>
        <div className="tabular text-3xl font-semibold leading-none">{fmtClock(now)}</div>
        <div className="mt-1 text-sm opacity-80">{fmtDate(now)}</div>
      </div>
      <div className={`absolute bottom-3 right-4 text-right text-xs ${dark ? "text-white/80" : "text-ink-2"}`}>
        {sun?.sunrise && <div>Sunrise {fmtClock(sun.sunrise)}</div>}
        {sun?.sunset && <div>Sunset {fmtClock(sun.sunset)}</div>}
      </div>
    </div>
  );
}
