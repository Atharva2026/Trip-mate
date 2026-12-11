import type { Breakpoint, Rehearsal, Severity } from "./types";
import { clockFromT, fmtClock, fmtDate, minutesOfDay } from "./format";
import { rgb, skyAt } from "./sky";

// A 4:5 image of the rehearsal, sized for chats and stories: the score, the
// worst day on its own sky, and what breaks. Drawn on a canvas so it needs no
// server and works offline.

const W = 1080;
const H = 1350;
const M = 76;
const C = {
  paper: "#f1f4f3",
  card: "#fbfcfc",
  ink: "#13202a",
  ink2: "#3b4d59",
  ink3: "#687a85",
  line: "#d3dcdc",
  route: "#0f8b8d",
  red: "rgb(200,55,45)",
  amber: "rgb(214,150,20)",
  tip: "rgb(79,97,112)",
};
const DISPLAY = '"Fraunces Variable", Georgia, serif';
const SANS = '"Inter Variable", system-ui, sans-serif';
const MONO = '"JetBrains Mono Variable", ui-monospace, monospace';
const RANK: Record<Severity, number> = { red: 0, amber: 1, tip: 2 };

const tone = (s: number) => (s >= 85 ? C.route : s >= 50 ? C.amber : C.red);

function lines(ctx: CanvasRenderingContext2D, text: string, max: number, maxLines: number) {
  const words = text.split(/\s+/);
  const out: string[] = [];
  let cur = "";
  for (const w of words) {
    const next = cur ? `${cur} ${w}` : w;
    if (ctx.measureText(next).width <= max || !cur) cur = next;
    else {
      out.push(cur);
      cur = w;
    }
  }
  if (cur) out.push(cur);
  if (out.length > maxLines) {
    const kept = out.slice(0, maxLines);
    let last = kept[maxLines - 1];
    while (last && ctx.measureText(`${last}…`).width > max) last = last.slice(0, -1);
    kept[maxLines - 1] = `${last.trimEnd()}…`;
    return kept;
  }
  return out;
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
}

// Severity is shape and colour, as in the app: octagon, triangle, circle.
function mark(ctx: CanvasRenderingContext2D, sev: Severity, cx: number, cy: number, r: number) {
  ctx.save();
  ctx.fillStyle = C[sev];
  ctx.beginPath();
  if (sev === "red") {
    for (let i = 0; i < 8; i++) {
      const a = Math.PI / 8 + (i * Math.PI) / 4;
      ctx.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a));
    }
  } else if (sev === "amber") {
    ctx.moveTo(cx, cy - r);
    ctx.lineTo(cx + r * 1.05, cy + r * 0.8);
    ctx.lineTo(cx - r * 1.05, cy + r * 0.8);
  } else ctx.arc(cx, cy, r * 0.8, 0, Math.PI * 2);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = "white";
  ctx.font = `700 ${Math.round(r * 1.2)}px ${SANS}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(sev === "tip" ? "i" : "!", cx, cy + (sev === "amber" ? r * 0.18 : 1));
  ctx.restore();
}

function worstDay(r: Rehearsal) {
  const days = [...new Set(r.timeline.map((e) => e.day_index))];
  const weight = (d: number) => r.breakpoints.filter((b) => b.day_index === d).reduce((a, b) => a + (b.severity === "red" ? 100 : b.severity === "amber" ? 10 : 0), 0);
  return days.sort((a, b) => weight(b) - weight(a) || a - b)[0] ?? 0;
}

export async function drawPostcard(r: Rehearsal, title: string) {
  await Promise.all([
    document.fonts.load(`500 80px ${DISPLAY}`),
    document.fonts.load(`600 30px ${SANS}`),
    document.fonts.load(`400 30px ${SANS}`),
    document.fonts.load(`400 24px ${MONO}`),
  ]).catch(() => undefined);
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = C.paper;
  ctx.fillRect(0, 0, W, H);
  ctx.textBaseline = "alphabetic";

  // Wordmark
  ctx.fillStyle = C.route;
  roundRect(ctx, M, 70, 34, 34, 9);
  ctx.fill();
  ctx.strokeStyle = "white";
  ctx.lineWidth = 3.5;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(M + 8, 95);
  ctx.bezierCurveTo(M + 14, 78, M + 20, 96, M + 26, 80);
  ctx.stroke();
  ctx.fillStyle = C.ink;
  ctx.font = `600 30px ${DISPLAY}`;
  ctx.fillText("TripMate Rehearsal", M + 50, 98);

  // Title
  ctx.font = `500 78px ${DISPLAY}`;
  const tl = lines(ctx, title, W - 2 * M, 2);
  tl.forEach((l, i) => ctx.fillText(l, M, 220 + i * 86));
  let y = 220 + (tl.length - 1) * 86;
  const first = r.timeline[0];
  const last = r.timeline[r.timeline.length - 1];
  const nDays = new Set(r.timeline.map((e) => e.day_index)).size;
  ctx.font = `400 30px ${SANS}`;
  ctx.fillStyle = C.ink2;
  if (first && last) ctx.fillText(`${fmtDate(first.start)} to ${fmtDate(last.end)}, ${nDays} ${nDays === 1 ? "day" : "days"}`, M, y + 62);
  y += 100;

  // Score
  ctx.fillStyle = tone(r.score);
  ctx.font = `500 250px ${DISPLAY}`;
  const scoreW = ctx.measureText(String(r.score)).width;
  ctx.fillText(String(r.score), M - 8, y + 230);
  const lx = M + scoreW + 36;
  ctx.fillStyle = C.ink;
  ctx.font = `600 34px ${SANS}`;
  ctx.fillText("Reality Score", lx, y + 120);
  ctx.font = `400 28px ${SANS}`;
  ctx.fillStyle = C.ink2;
  const parts = [
    r.counts.red ? `${r.counts.red} ${r.counts.red === 1 ? "thing breaks" : "things break"}` : "nothing breaks",
    r.counts.amber ? `${r.counts.amber} tight` : null,
  ].filter(Boolean);
  ctx.fillText(parts.join(", "), lx, y + 164);
  ctx.fillStyle = C.ink3;
  ctx.fillText(`${Math.round(r.confidence * 100)}% of facts verified`, lx, y + 204);
  y += 300;

  // The worst day on its own sky
  const day = worstDay(r);
  const evs = r.timeline.filter((e) => e.day_index === day);
  const sun = r.sun.find((s) => s.day_index === day);
  const rise = sun?.sunrise ? minutesOfDay(sun.sunrise) : 390;
  const set = sun?.sunset ? minutesOfDay(sun.sunset) : 1080;
  const t0 = Math.min(...evs.map((e) => e.t0));
  const t1 = Math.max(...evs.map((e) => e.t1));
  const m0 = minutesOfDay(clockFromT(r.trip_start, t0)) - 30;
  const m1 = m0 + (t1 - t0) + 60;
  const sx = M;
  const sw = W - 2 * M;
  const sy = y + 40;
  const sh = 150;
  const xAt = (min: number) => sx + ((min - m0) / (m1 - m0)) * sw;
  ctx.fillStyle = C.ink2;
  ctx.font = `600 26px ${SANS}`;
  const dayLabel = `Day ${day + 1}, ${first ? fmtDate(clockFromT(r.trip_start, t0)) : ""}, as it really plays out`;
  ctx.fillText(dayLabel, M, y + 18);
  const g = ctx.createLinearGradient(sx, 0, sx + sw, 0);
  for (let i = 0; i <= 30; i++) {
    const k = i / 30;
    g.addColorStop(k, rgb(skyAt(m0 + k * (m1 - m0), rise, set)));
  }
  roundRect(ctx, sx, sy, sw, sh, 26);
  ctx.fillStyle = g;
  ctx.fill();
  ctx.save();
  roundRect(ctx, sx, sy, sw, sh, 26);
  ctx.clip();
  for (const s of r.stops.filter((x) => x.day_index === day)) {
    const a = xAt(minutesOfDay(s.start));
    const b = Math.max(a + 14, xAt(minutesOfDay(s.end)));
    ctx.fillStyle = "rgba(255,255,255,0.9)";
    roundRect(ctx, a, sy + sh * 0.56, b - a, 22, 11);
    ctx.fill();
  }
  ctx.restore();
  const dayBps = r.breakpoints.filter((b) => b.day_index === day && b.severity !== "tip");
  for (const b of dayBps) {
    const x = xAt(minutesOfDay(b.sim_time));
    ctx.strokeStyle = "rgba(255,255,255,0.75)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x, sy + 46);
    ctx.lineTo(x, sy + sh - 14);
    ctx.stroke();
    mark(ctx, b.severity, x, sy + 30, 15);
  }
  ctx.font = `400 22px ${MONO}`;
  ctx.fillStyle = C.ink3;
  ctx.textAlign = "center";
  for (let h = Math.ceil(m0 / 180) * 3; h * 60 <= m1; h += 3) {
    const x = xAt(h * 60);
    if (x < sx + 30 || x > sx + sw - 30) continue;
    ctx.fillText(fmtClock(`2000-01-01T${String(h % 24).padStart(2, "0")}:00:00`), x, sy + sh + 38);
  }
  ctx.textAlign = "left";
  y = sy + sh + 100;

  // What breaks
  const top: Breakpoint[] = [...r.breakpoints]
    .filter((b) => b.severity !== "tip")
    .sort((a, b) => RANK[a.severity] - RANK[b.severity] || a.t - b.t)
    .slice(0, 3);
  if (!top.length) {
    ctx.font = `500 44px ${DISPLAY}`;
    ctx.fillStyle = C.ink;
    ctx.fillText("Nothing breaks.", M, y + 20);
  }
  top.forEach((b, i) => {
    const ry = y + i * 62;
    mark(ctx, b.severity, M + 15, ry - 10, 15);
    ctx.font = `400 24px ${MONO}`;
    ctx.fillStyle = C.ink3;
    const when = `Day ${b.day_index + 1}, ${fmtClock(b.sim_time)}`;
    ctx.fillText(when, M + 46, ry);
    const wx = M + 46 + Math.max(250, ctx.measureText(when).width + 24);
    ctx.font = `600 30px ${SANS}`;
    ctx.fillStyle = C.ink;
    ctx.fillText(lines(ctx, b.title, W - M - wx, 1)[0], wx, ry);
  });

  ctx.font = `400 24px ${SANS}`;
  ctx.fillStyle = C.ink3;
  ctx.fillText("Rehearsed against real roads, opening hours, the sun and the budget.", M, H - 60);
  return canvas;
}
