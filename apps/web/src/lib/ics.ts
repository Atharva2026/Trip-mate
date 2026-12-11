import type { PlanDoc, Rehearsal } from "./types";
import { clockParts } from "./format";

// The rehearsed schedule as a calendar file: the times are when things will
// really happen, not when the original plan said.

const pad = (n: number) => String(n).padStart(2, "0");

function utc(iso: string, offsetMin: number) {
  const { y, mo, da, h, m } = clockParts(iso);
  const d = new Date(Date.UTC(y, mo - 1, da, h, m) - offsetMin * 60000);
  return `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}T${pad(d.getUTCHours())}${pad(d.getUTCMinutes())}00Z`;
}

const esc = (s: string) => s.replace(/\\/g, "\\\\").replace(/;/g, "\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");

// RFC 5545: lines longer than 75 octets continue on the next line after a space.
function fold(line: string) {
  const enc = new TextEncoder();
  const out: string[] = [];
  let cur = "";
  let bytes = 0;
  for (const ch of line) {
    const n = enc.encode(ch).length;
    if (bytes + n > (out.length ? 74 : 75)) {
      out.push(cur);
      cur = "";
      bytes = 0;
    }
    cur += ch;
    bytes += n;
  }
  out.push(cur);
  return out.join("\r\n ");
}

export function buildIcs(doc: PlanDoc, r: Rehearsal) {
  const off = doc.tz_offset_min ?? 330;
  const stamp = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//TripMate Rehearsal//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", `X-WR-CALNAME:${esc(doc.title)}`];
  for (const s of r.stops) {
    const probs = r.breakpoints.filter((b) => b.stop_id === s.stop_id && b.severity !== "tip");
    const desc = [
      ...(probs.length ? probs.map((b) => `${b.severity === "red" ? "Breaks" : "Tight"}: ${b.title}. ${b.message}`) : ["Nothing breaks here in the rehearsal."]),
      "",
      "Times come from the rehearsal, not the original plan.",
    ].join("\n");
    lines.push(
      "BEGIN:VEVENT",
      `UID:${r.plan_id}-${s.stop_id}@tripmate-rehearsal`,
      `DTSTAMP:${stamp}`,
      `DTSTART:${utc(s.start, off)}`,
      `DTEND:${utc(s.end, off)}`,
      `SUMMARY:${esc(s.name)}`,
      `DESCRIPTION:${esc(desc)}`,
      ...(s.lat !== null && s.lon !== null ? [`LOCATION:${esc(s.name)}`, `GEO:${s.lat};${s.lon}`] : []),
      "END:VEVENT",
    );
  }
  lines.push("END:VCALENDAR");
  return lines.map(fold).join("\r\n") + "\r\n";
}

export function slugify(s: string) {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "trip";
}

export function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function downloadIcs(doc: PlanDoc, r: Rehearsal) {
  downloadBlob(new Blob([buildIcs(doc, r)], { type: "text/calendar;charset=utf-8" }), `${slugify(doc.title)}.ics`);
}
