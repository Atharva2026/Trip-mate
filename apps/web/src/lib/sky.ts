// One sky model for the whole app: the hero strip, the scrubber track and the sky clock
// all paint the same light, keyed to the day's real sunrise and sunset.

export type RGB = [number, number, number];

const NIGHT: RGB = [24, 35, 64];
const INDIGO: RGB = [64, 76, 132];
const PEACH: RGB = [240, 172, 134];
const MORNING: RGB = [178, 214, 236];
const NOON: RGB = [196, 226, 244];
const GOLD: RGB = [246, 199, 104];
const ROSE: RGB = [216, 124, 112];

// (minutes relative to sunrise or sunset, colour)
function keyframes(rise: number, set: number): [number, RGB][] {
  return [
    [rise - 70, NIGHT],
    [rise - 30, INDIGO],
    [rise, PEACH],
    [rise + 55, MORNING],
    [(rise + set) / 2, NOON],
    [set - 70, MORNING],
    [set - 25, GOLD],
    [set + 8, ROSE],
    [set + 35, INDIGO],
    [set + 75, NIGHT],
  ];
}

export function skyAt(min: number, rise: number, set: number): RGB {
  const ks = keyframes(rise, set);
  if (min <= ks[0][0]) return NIGHT;
  for (let i = 1; i < ks.length; i++) {
    const [m1, c1] = ks[i];
    if (min <= m1) {
      const [m0, c0] = ks[i - 1];
      const k = (min - m0) / (m1 - m0 || 1);
      return c0.map((x, j) => Math.round(x + (c1[j] - x) * k)) as RGB;
    }
  }
  return NIGHT;
}

export const rgb = (c: RGB, a = 1) => (a === 1 ? `rgb(${c.join(",")})` : `rgba(${c.join(",")},${a})`);

/** Is this sky dark enough that text on it should be white? */
export const isDark = (c: RGB) => 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] < 150;

/** A left-to-right CSS gradient of the sky between two minutes-of-day. */
export function skyGradient(m0: number, m1: number, rise: number, set: number, steps = 28): string {
  const span = Math.max(1, m1 - m0);
  const stops = Array.from({ length: steps + 1 }, (_, i) => {
    const m = m0 + (span * i) / steps;
    return `${rgb(skyAt(m, rise, set))} ${((i / steps) * 100).toFixed(1)}%`;
  });
  return `linear-gradient(90deg, ${stops.join(", ")})`;
}
