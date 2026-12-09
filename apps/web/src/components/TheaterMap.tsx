import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Map, useControl, type MapRef } from "react-map-gl/maplibre";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { PathLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import { TripsLayer } from "@deck.gl/geo-layers";
import type { Layer } from "@deck.gl/core";
import type { Breakpoint, PathSegment, Rehearsal, StopTiming } from "../lib/types";
import { tFromClock } from "../lib/format";
import { SEVERITY } from "./Severity";

const STYLE = "https://tiles.openfreemap.org/styles/positron";
const TEAL: [number, number, number] = [15, 139, 141];

function DeckOverlay({ layers }: { layers: Layer[] }) {
  const overlay = useControl<MapboxOverlay>(() => new MapboxOverlay({ interleaved: false, layers: [] }));
  overlay.setProps({ layers });
  return null;
}

export function positionAt(r: Rehearsal, t: number): [number, number] | null {
  for (const seg of r.path) {
    const pts = seg.points;
    if (pts.length < 2 || t < pts[0][2] || t > pts[pts.length - 1][2]) continue;
    for (let i = 1; i < pts.length; i++) {
      if (t <= pts[i][2]) {
        const [x0, y0, t0] = pts[i - 1];
        const [x1, y1, t1] = pts[i];
        const k = t1 > t0 ? (t - t0) / (t1 - t0) : 1;
        return [x0 + (x1 - x0) * k, y0 + (y1 - y0) * k];
      }
    }
  }
  let last: [number, number] | null = null;
  for (const s of r.stops) {
    if (s.lat === null || s.lon === null) continue;
    if (tFromClock(r.trip_start, s.arrive) <= t + 0.5) last = [s.lon, s.lat];
  }
  return last ?? (r.stops.find((s) => s.lat !== null) ? [r.stops.find((s) => s.lat !== null)!.lon!, r.stops.find((s) => s.lat !== null)!.lat!] : null);
}

export function TheaterMap({ r, t, day, selected, onSelect }: { r: Rehearsal; t: number; day: number; selected: string | null; onSelect: (b: Breakpoint) => void }) {
  const ref = useRef<MapRef>(null);
  const daySegs = useMemo(() => r.path.filter((p) => p.day_index === day), [r, day]);
  const dayStops = useMemo(() => r.stops.filter((s) => s.day_index === day && s.lat !== null), [r, day]);
  const dayBps = useMemo(() => r.breakpoints.filter((b) => b.day_index === day && b.lat !== null), [r, day]);

  const [loaded, setLoaded] = useState(false);
  const fit = useCallback(() => {
    const pts = [...dayStops.map((s) => [s.lon!, s.lat!]), ...daySegs.flatMap((s) => s.points.map((p) => [p[0], p[1]]))];
    if (!pts.length || !ref.current) return;
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    ref.current.fitBounds(
      [
        [Math.min(...xs), Math.min(...ys)],
        [Math.max(...xs), Math.max(...ys)],
      ],
      { padding: 70, duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 900, maxZoom: 15 },
    );
  }, [dayStops, daySegs]);
  useEffect(() => {
    if (loaded) fit();
  }, [loaded, day, fit]);

  const here = positionAt(r, t);
  // Label only where you are or where you're heading, so names never pile up.
  const focus = r.stops.find((st) => st.day_index === day && st.lat !== null && tFromClock(r.trip_start, st.end) >= t) ?? dayStops[dayStops.length - 1];
  const visited = new Set(r.stops.filter((s) => tFromClock(r.trip_start, s.arrive) <= t + 0.5).map((s) => s.stop_id));

  const layers: Layer[] = [
    new PathLayer<PathSegment>({
      id: "route-ahead",
      data: daySegs,
      getPath: (d) => d.points.map((p) => [p[0], p[1]] as [number, number]),
      getColor: [...TEAL, 70],
      getWidth: 4,
      widthUnits: "pixels",
      capRounded: true,
      jointRounded: true,
    }),
    new TripsLayer<PathSegment>({
      id: "route-travelled",
      data: daySegs,
      getPath: (d) => d.points.map((p) => [p[0], p[1]] as [number, number]),
      getTimestamps: (d) => d.points.map((p) => p[2]),
      getColor: TEAL,
      currentTime: t,
      trailLength: 100000,
      fadeTrail: false,
      getWidth: 6,
      widthUnits: "pixels",
      capRounded: true,
      jointRounded: true,
    }),
    new ScatterplotLayer<StopTiming>({
      id: "stops",
      data: dayStops,
      getPosition: (s) => [s.lon!, s.lat!],
      getRadius: 6,
      radiusUnits: "pixels",
      getFillColor: (s) => (visited.has(s.stop_id) ? TEAL : [255, 255, 255]),
      getLineColor: TEAL,
      lineWidthUnits: "pixels",
      getLineWidth: 2,
      stroked: true,
      updateTriggers: { getFillColor: [Math.round(t)] },
    }),
    new TextLayer<StopTiming>({
      id: "stop-names",
      data: focus ? [focus] : [],
      getPosition: (s) => [s.lon!, s.lat!],
      getText: (s) => s.name,
      getSize: 13,
      getColor: [20, 33, 43],
      getPixelOffset: [0, -16],
      fontFamily: "Inter Variable, sans-serif",
      outlineWidth: 4,
      outlineColor: [243, 246, 247],
      fontSettings: { sdf: true },
      characterSet: "auto",
    }),
    new ScatterplotLayer<Breakpoint>({
      id: "breakpoints",
      data: dayBps.filter((b) => b.severity !== "tip"),
      getPosition: (b) => [b.lon!, b.lat!],
      getRadius: (b) => (b.id === selected ? 16 : 11),
      radiusUnits: "pixels",
      getFillColor: (b) => [...SEVERITY[b.severity].hex, b.t <= t ? 220 : 90] as [number, number, number, number],
      getLineColor: [255, 255, 255],
      lineWidthUnits: "pixels",
      getLineWidth: 2,
      stroked: true,
      pickable: true,
      onClick: (info) => info.object && onSelect(info.object as Breakpoint),
      updateTriggers: { getFillColor: [Math.round(t)], getRadius: [selected] },
    }),
    new ScatterplotLayer<[number, number]>({
      id: "you",
      data: here ? [here] : [],
      getPosition: (p) => p,
      getRadius: 9,
      radiusUnits: "pixels",
      getFillColor: [20, 33, 43],
      getLineColor: [255, 255, 255],
      lineWidthUnits: "pixels",
      getLineWidth: 3,
      stroked: true,
    }),
  ];

  const first = dayStops[0];
  return (
    <Map
      ref={ref}
      initialViewState={{ longitude: first?.lon ?? 78.9, latitude: first?.lat ?? 21, zoom: first ? 11 : 4 }}
      mapStyle={STYLE}
      style={{ width: "100%", height: "100%" }}
      attributionControl={{ compact: true }}
      onLoad={() => setLoaded(true)}
    >
      <DeckOverlay layers={layers} />
    </Map>
  );
}
