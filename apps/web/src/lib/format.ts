// The engine sends naive local datetimes ("2026-12-12T15:10:00"). Read their
// clock fields directly so the browser's own time zone never shifts them.

export function clockParts(iso: string) {
  const [d, t = "00:00"] = iso.split("T");
  const [h, m] = t.split(":").map(Number);
  const [y, mo, da] = d.split("-").map(Number);
  return { y, mo, da, h, m };
}

export function fmtClock(iso: string) {
  const { h, m } = clockParts(iso);
  const ap = h < 12 ? "am" : "pm";
  const hh = h % 12 === 0 ? 12 : h % 12;
  return m === 0 ? `${hh} ${ap}` : `${hh}:${String(m).padStart(2, "0")} ${ap}`;
}

export function fmtHHMM(hhmm: string | null) {
  if (!hhmm) return "—";
  return fmtClock(`2000-01-01T${hhmm}:00`);
}

const DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function fmtDate(isoDate: string) {
  const { y, mo, da } = clockParts(isoDate.length === 10 ? `${isoDate}T00:00` : isoDate);
  const d = new Date(Date.UTC(y, mo - 1, da));
  return `${DOW[d.getUTCDay()]} ${da} ${MON[mo - 1]}`;
}

export function minutesOfDay(iso: string) {
  const { h, m } = clockParts(iso);
  return h * 60 + m;
}

export function inr(n: number | null | undefined) {
  if (n === null || n === undefined) return "—";
  const neg = n < 0;
  const s = Math.round(Math.abs(n)).toString();
  const last3 = s.slice(-3);
  const rest = s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return `${neg ? "-" : ""}₹${rest ? rest + "," : ""}${last3}`;
}

export function fmtMinutes(m: number) {
  const r = Math.round(m);
  if (r < 60) return `${r} min`;
  const h = Math.floor(r / 60);
  const mm = r % 60;
  return mm ? `${h} h ${mm} min` : `${h} h`;
}

export function clockFromT(tripStart: string, t: number) {
  const { y, mo, da, h, m } = clockParts(tripStart);
  const d = new Date(Date.UTC(y, mo - 1, da, h, m) + t * 60000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())}T${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:00`;
}

export function tFromClock(tripStart: string, iso: string) {
  const a = clockParts(tripStart);
  const b = clockParts(iso);
  return (Date.UTC(b.y, b.mo - 1, b.da, b.h, b.m) - Date.UTC(a.y, a.mo - 1, a.da, a.h, a.m)) / 60000;
}
