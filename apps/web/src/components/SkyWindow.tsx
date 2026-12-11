import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
  type RefObject,
} from "react";
import clsx from "clsx";

export type Phase = "dawn" | "day" | "dusk" | "night";

/*
 * The home-page hero: a small diorama of the Konkan coast under the sky outside right now.
 * Every layer is flat SVG or CSS, shaded with gradients, so it needs no WebGL. Depth comes from
 * layers that move at different speeds as the pointer moves or the page scrolls, plus a slight tilt.
 */

type Pair = [string, string];
interface Look {
  sky: string;
  text: string;
  sun: { kind: "sun" | "moon"; place: string; face: string; glow: string };
  mountains: Pair;
  back: Pair;
  mid: Pair;
  near: Pair;
  sea: Pair;
  tree: Pair;
  rim: string;
  cloud: string;
  birds: boolean;
  lamp: boolean;
}

const SUN_FACE =
  "radial-gradient(circle at 34% 30%, #fff7d6 0%, #ffd669 30%, #f8b634 66%, #ec9518 100%)";
const SUN_GLOW =
  "0 0 0 14px rgb(255 200 90 / 0.16), 0 0 70px 20px rgb(255 190 70 / 0.45), inset -9px -12px 20px rgb(205 115 0 / 0.35)";

const LOOKS: Record<Phase, Look> = {
  dawn: {
    sky: "linear-gradient(180deg, #f5b39c 0%, #fbd9bf 40%, #d9edf1 100%)",
    text: "text-ink",
    sun: {
      kind: "sun",
      place:
        "right-[9%] top-[7.5%] size-14 sm:top-auto sm:right-[30%] sm:bottom-[47%] sm:size-28",
      face: SUN_FACE,
      glow: SUN_GLOW,
    },
    mountains: ["#d6b3c0", "#f0d8d2"],
    back: ["#bcd7b8", "#94bca1"],
    mid: ["#9ac6a5", "#5f9c84"],
    near: ["#73ac8c", "#3f7f6b"],
    sea: ["#72c8c3", "#3d97a1"],
    tree: ["#97c9a4", "#4a8a6c"],
    rim: "#fff1df",
    cloud: "#fff1ea",
    birds: true,
    lamp: false,
  },
  day: {
    sky: "linear-gradient(180deg, #5cb6e3 0%, #9fd7ef 48%, #e2f3f8 100%)",
    text: "text-ink",
    sun: {
      kind: "sun",
      place:
        "right-[8%] top-[7.5%] size-14 sm:right-[9%] sm:top-[9%] sm:size-24",
      face: SUN_FACE,
      glow: SUN_GLOW,
    },
    mountains: ["#a5c8d6", "#d3e9ef"],
    back: ["#aad6b8", "#80b99b"],
    mid: ["#82c39d", "#4d997b"],
    near: ["#5dab84", "#2e7961"],
    sea: ["#3fc1be", "#1d8c96"],
    tree: ["#77c491", "#2f7d5f"],
    rim: "#f4fff6",
    cloud: "#ffffff",
    birds: true,
    lamp: false,
  },
  dusk: {
    sky: "linear-gradient(180deg, #3d3f7e 0%, #b9547a 45%, #f59a52 80%, #f9c46b 100%)",
    text: "text-white",
    sun: {
      kind: "sun",
      place:
        "right-[9%] top-[7.5%] size-14 sm:top-auto sm:right-[18%] sm:bottom-[32%] sm:size-32",
      face: "radial-gradient(circle at 34% 30%, #fff1c9 0%, #ffcf7a 34%, #f99a4a 74%, #e0703a 100%)",
      glow: "0 0 0 16px rgb(255 190 120 / 0.14), 0 0 90px 30px rgb(255 160 90 / 0.45), inset -10px -14px 22px rgb(190 80 40 / 0.35)",
    },
    mountains: ["#8b6c99", "#c98c9c"],
    back: ["#806d94", "#5f5882"],
    mid: ["#5f5e88", "#40476d"],
    near: ["#404b6f", "#263252"],
    sea: ["#517a98", "#2c4f6e"],
    tree: ["#6d7299", "#363e63"],
    rim: "#ffc9a0",
    cloud: "#ffd3c4",
    birds: true,
    lamp: true,
  },
  night: {
    sky: "linear-gradient(180deg, #0f1730 0%, #1d2a52 60%, #31427a 100%)",
    text: "text-white",
    sun: {
      kind: "moon",
      place: "right-[10%] top-[8%] size-10 sm:top-[10%] sm:size-16",
      face: "radial-gradient(circle at 34% 30%, #fffdf3 0%, #f1e9cf 55%, #cbbf9b 100%)",
      glow: "0 0 0 12px rgb(243 239 224 / 0.06), 0 0 50px 14px rgb(243 239 224 / 0.22), inset -6px -8px 14px rgb(110 100 70 / 0.4)",
    },
    mountains: ["#2d3c69", "#34457b"],
    back: ["#30426f", "#243560"],
    mid: ["#26375d", "#1b2a4c"],
    near: ["#1d2b4b", "#121d38"],
    sea: ["#29486f", "#182f52"],
    tree: ["#33497a", "#17264a"],
    rim: "#7f93c9",
    cloud: "#7e8fbd",
    birds: false,
    lamp: true,
  },
};

export function phaseNow(d = new Date()): Phase {
  const h = d.getHours() + d.getMinutes() / 60;
  if (h >= 5 && h < 8) return "dawn";
  if (h >= 8 && h < 16.5) return "day";
  if (h >= 16.5 && h < 19) return "dusk";
  return "night";
}

// Landscape, in a 1200 x 420 box anchored bottom-right (the right side is what phones see).
const MOUNTAINS =
  "M0 252 L80 214 L140 234 L230 176 L320 226 L400 200 L490 242 L590 212 L680 238 L770 190 L850 228 L945 184 L1035 226 L1115 202 L1200 232";
const BACK =
  "M0 268 C 140 236, 260 246, 380 262 S 620 222, 780 246 S 1060 232, 1200 244";
const MID =
  "M0 312 C 160 286, 300 300, 430 316 S 660 272, 820 292 S 1080 286, 1200 296";
const NEAR =
  "M0 362 C 180 340, 340 352, 500 364 S 820 334, 980 352 S 1140 350, 1200 344";
const SEA = "M0 394 C 200 386, 400 400, 600 392 S 1000 386, 1200 394";
const ROUTE =
  "M70 360 C 200 338, 300 350, 430 334 S 640 300, 770 304 S 930 298, 1002 290";
const PIN_AT: [number, number] = [1002, 290];
const DOTS = 30;
const DOT_STEP_MS = 55;
const ROUTE_START_MS = 900;

const fill = (top: string) => `${top} V420 H0 Z`;

export function SkyWindow({
  children,
  phase: forced,
}: {
  children: ReactNode;
  phase?: Phase;
}) {
  const phase = forced ?? phaseNow();
  const look = LOOKS[phase];
  const root = useRef<HTMLDivElement>(null);
  useDepth(root);
  const pinDelay = ROUTE_START_MS + DOTS * DOT_STEP_MS;
  return (
    <div
      ref={root}
      className={clsx(
        "sky-root relative isolate overflow-hidden rounded-[2rem] sm:rounded-[2.5rem]",
        look.text,
      )}
      style={
        {
          background: look.sky,
          "--cloud": look.cloud,
          "--pin-delay": `${pinDelay}ms`,
        } as CSSProperties
      }
    >
      <Defs look={look} />
      <div
        aria-hidden
        className="sky-scene pointer-events-none absolute inset-0 -z-10"
      >
        {/* Sun or moon, furthest back */}
        <Layer depth={5} lift={0.55} delay={0}>
          <div className={clsx("absolute", look.sun.place)}>
            <div
              className="sun-float size-full rounded-full"
              style={{ background: look.sun.face, boxShadow: look.sun.glow }}
            />
          </div>
          {phase === "night" && <Stars />}
        </Layer>

        <Layer depth={8} lift={0.45} delay={250}>
          <Clouds dim={phase === "night"} />
        </Layer>

        <Layer depth={9} lift={0.4} delay={80} land>
          <Land>
            <path d={fill(MOUNTAINS)} fill="url(#sky-mountains)" />
            <path
              d={MOUNTAINS}
              fill="none"
              stroke={look.rim}
              strokeOpacity="0.35"
              strokeWidth="2"
              strokeLinejoin="round"
            />
          </Land>
        </Layer>

        <Layer depth={14} lift={0.3} delay={180} land>
          <Land>
            <Hill
              top={BACK}
              grad="sky-back"
              rim={look.rim}
              crest={[620, 232, 190]}
            />
            {[
              [250, 254, 0.9],
              [278, 257, 0.75],
              [652, 233, 0.85],
              [676, 236, 0.7],
              [1080, 238, 0.8],
            ].map(([x, y, s]) => (
              <Tree key={x} x={x} y={y} s={s} />
            ))}
            <Lighthouse x={520} y={256} lamp={look.lamp} />
          </Land>
        </Layer>

        <Layer depth={21} lift={0.2} delay={280} land>
          <Land>
            <Hill
              top={MID}
              grad="sky-mid"
              rim={look.rim}
              crest={[690, 282, 200]}
            />
            <Tree x={188} y={303} s={1.05} />
            <Tree x={214} y={306} s={0.85} />
            <Tree x={880} y={292} s={0.95} />
          </Land>
        </Layer>

        <Layer depth={30} lift={0.1} delay={380} land>
          <Land>
            <Hill
              top={NEAR}
              grad="sky-near"
              rim={look.rim}
              crest={[860, 340, 220]}
            />
            <Palm x={1112} y={350} s={1.1} />
            <Palm x={1158} y={348} s={0.9} flip />
            <Palm x={36} y={356} s={0.95} flip />
            <path d={fill(SEA)} fill="url(#sky-sea)" />
            <path
              className="sea-glint"
              d="M60 406 q 18 -6 36 0 t 36 0 M470 410 q 18 -6 36 0 t 36 0 M860 404 q 18 -6 36 0 t 36 0"
              fill="none"
              stroke="#fff"
              strokeOpacity="0.55"
              strokeWidth="2.5"
              strokeLinecap="round"
            />
          </Land>
        </Layer>

        {/* The route and the pin float just above the ground */}
        <Layer depth={25} lift={0.15} land>
          <Land>
            <Route />
            <Pin />
          </Land>
        </Layer>

        {look.birds && <Birds />}
      </div>
      {children}
    </div>
  );
}

/** Parallax and tilt: write the smoothed pointer position and scroll into CSS variables on the hero. */
function useDepth(ref: RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const el = ref.current;
    if (!el || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
    let tx = 0,
      ty = 0,
      x = 0,
      y = 0,
      ts = 0,
      s = 0,
      raf = 0;
    const tick = () => {
      x += (tx - x) * 0.07;
      y += (ty - y) * 0.07;
      s += (ts - s) * 0.25;
      el.style.setProperty("--px", x.toFixed(4));
      el.style.setProperty("--py", y.toFixed(4));
      el.style.setProperty("--sy", s.toFixed(1));
      raf =
        Math.abs(tx - x) + Math.abs(ty - y) > 0.0008 || Math.abs(ts - s) > 0.2
          ? requestAnimationFrame(tick)
          : 0;
    };
    const kick = () => {
      if (!raf) raf = requestAnimationFrame(tick);
    };
    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      tx = Math.max(
        -1,
        Math.min(1, ((e.clientX - r.left) / r.width - 0.5) * 2),
      );
      ty = Math.max(
        -1,
        Math.min(1, ((e.clientY - r.top) / r.height - 0.5) * 2),
      );
      kick();
    };
    const leave = () => {
      tx = ty = 0;
      kick();
    };
    const scroll = () => {
      const next = Math.min(window.scrollY, el.offsetHeight);
      if (next !== ts) {
        ts = next;
        kick();
      }
    };
    if (fine) {
      el.addEventListener("pointermove", move);
      el.addEventListener("pointerleave", leave);
    }
    window.addEventListener("scroll", scroll, { passive: true });
    return () => {
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerleave", leave);
      window.removeEventListener("scroll", scroll);
      cancelAnimationFrame(raf);
    };
  }, [ref]);
}

function Layer({
  depth,
  lift,
  delay,
  land,
  children,
}: {
  depth: number;
  lift: number;
  delay?: number;
  land?: boolean;
  children: ReactNode;
}) {
  return (
    <div
      className={clsx(
        "sky-layer absolute",
        land
          ? "inset-x-[-5%] bottom-[-3%] h-[46%] sm:bottom-14 sm:h-[80%]"
          : "inset-[-4%]",
      )}
      style={{ "--d": depth, "--s": lift } as CSSProperties}
    >
      <div
        className={clsx("size-full", delay !== undefined && "sky-in")}
        style={{ animationDelay: `${delay ?? 0}ms` }}
      >
        {children}
      </div>
    </div>
  );
}

function Land({ children }: { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 1200 420"
      preserveAspectRatio="xMaxYMax slice"
      className="size-full overflow-visible"
    >
      {children}
    </svg>
  );
}

/** A hill: soft shadow cast on whatever is behind it, a gradient body, a lit rim and a sheen on the crest. */
function Hill({
  top,
  grad,
  rim,
  crest,
}: {
  top: string;
  grad: string;
  rim: string;
  crest: [number, number, number];
}) {
  return (
    <g>
      <path
        d={fill(top)}
        transform="translate(0 -8)"
        fill="#0d1630"
        opacity="0.16"
        filter="url(#sky-soft)"
      />
      <path d={fill(top)} fill={`url(#${grad})`} />
      <ellipse
        cx={crest[0]}
        cy={crest[1] + 14}
        rx={crest[2]}
        ry="26"
        fill="url(#sky-sheen)"
      />
      <path
        d={top}
        fill="none"
        stroke={rim}
        strokeOpacity="0.55"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
    </g>
  );
}

function Defs({ look }: { look: Look }) {
  const v = (id: string, [a, b]: Pair) => (
    <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stopColor={a} />
      <stop offset="1" stopColor={b} />
    </linearGradient>
  );
  return (
    <svg aria-hidden width="0" height="0" className="absolute">
      <defs>
        <linearGradient id="sky-mountains" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={look.mountains[0]} />
          <stop offset="0.45" stopColor={look.mountains[1]} />
        </linearGradient>
        {v("sky-back", look.back)}
        {v("sky-mid", look.mid)}
        {v("sky-near", look.near)}
        {v("sky-sea", look.sea)}
        <radialGradient id="sky-sheen">
          <stop offset="0" stopColor="#fff" stopOpacity="0.28" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="sky-tree" cx="0.35" cy="0.3" r="0.75">
          <stop offset="0" stopColor={look.tree[0]} />
          <stop offset="1" stopColor={look.tree[1]} />
        </radialGradient>
        <linearGradient id="sky-frond" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={look.tree[0]} />
          <stop offset="1" stopColor={look.tree[1]} />
        </linearGradient>
        <radialGradient id="sky-dot" cx="0.35" cy="0.3" r="0.7">
          <stop offset="0" stopColor="#fff6d2" />
          <stop offset="0.55" stopColor="#ffc24d" />
          <stop offset="1" stopColor="#e8930f" />
        </radialGradient>
        <linearGradient id="sky-pin" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#ff86a0" />
          <stop offset="0.5" stopColor="#e5466b" />
          <stop offset="1" stopColor="#c02a50" />
        </linearGradient>
        <radialGradient id="sky-hole" cx="0.4" cy="0.35" r="0.7">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="1" stopColor="#f1d9df" />
        </radialGradient>
        <radialGradient id="sky-lamp">
          <stop offset="0" stopColor="#ffe3a0" stopOpacity="0.9" />
          <stop offset="1" stopColor="#ffe3a0" stopOpacity="0" />
        </radialGradient>
        <filter id="sky-soft" x="-10%" y="-30%" width="120%" height="160%">
          <feGaussianBlur stdDeviation="7" />
        </filter>
        <filter id="sky-blur2" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="2.5" />
        </filter>
      </defs>
    </svg>
  );
}

function Tree({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <ellipse cx="5" cy="1" rx="14" ry="3.5" fill="#0d1630" opacity="0.18" />
      <rect x="-1.8" y="-15" width="3.6" height="15" rx="1.6" fill="#6e5440" />
      <circle cy="-26" r="13.5" fill="url(#sky-tree)" />
    </g>
  );
}

function Palm({
  x,
  y,
  s = 1,
  flip,
}: {
  x: number;
  y: number;
  s?: number;
  flip?: boolean;
}) {
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -s : s} ${s})`}>
      <ellipse cx="8" cy="1" rx="18" ry="4" fill="#0d1630" opacity="0.18" />
      <path
        d="M0 0 C 2 -18 6 -34 13 -50"
        fill="none"
        stroke="#7a5b40"
        strokeWidth="4.5"
        strokeLinecap="round"
      />
      <g fill="url(#sky-frond)">
        <path d="M13 -50 c -10 -7 -23 -5 -31 6 c 10 -4 21 -4 31 -6z" />
        <path d="M13 -50 c 8 -10 23 -10 31 -1 c -10 -3 -21 -3 -31 1z" />
        <path d="M13 -50 c -4 -12 -15 -19 -25 -18 c 8 4 17 10 25 18z" />
        <path d="M13 -50 c 6 -13 17 -17 27 -14 c -10 2 -19 6 -27 14z" />
        <path d="M13 -50 c 3 6 -1 19 -10 25 c 4 -8 6 -17 10 -25z" />
      </g>
    </g>
  );
}

function Lighthouse({ x, y, lamp }: { x: number; y: number; lamp: boolean }) {
  return (
    <g transform={`translate(${x} ${y}) scale(0.9)`}>
      {lamp && <circle cy="-50" r="26" fill="url(#sky-lamp)" />}
      <ellipse cx="6" cy="1" rx="15" ry="3" fill="#0d1630" opacity="0.18" />
      <path d="M-8 0 L-5 -44 L5 -44 L8 0Z" fill="#f7f4ee" />
      <path d="M-7.3 -10 L-6.6 -20 L6.6 -20 L7.3 -10Z" fill="#e5466b" />
      <path d="M-6 -30 L-5.4 -38 L5.4 -38 L6 -30Z" fill="#e5466b" />
      <path d="M0 0 L0 -44 L5 -44 L8 0Z" fill="#0d1630" opacity="0.14" />
      <rect
        x="-4.5"
        y="-52"
        width="9"
        height="8"
        rx="1.5"
        fill={lamp ? "#ffd27a" : "#d6eef3"}
      />
      <path d="M-6.5 -52 L0 -59 L6.5 -52Z" fill="#1a2238" />
    </g>
  );
}

/** Route dots appear one by one from the start marker to the pin, each with its shadow on the ground. */
function Route() {
  const ref = useRef<SVGPathElement>(null);
  const [dots, setDots] = useState<[number, number][]>([]);
  useLayoutEffect(() => {
    const p = ref.current;
    if (!p) return;
    const len = p.getTotalLength();
    // Stop short of the pin so the last dot sits under its tip.
    setDots(
      Array.from({ length: DOTS }, (_, i) => {
        const pt = p.getPointAtLength(((i + 0.5) / DOTS) * (len - 14));
        return [pt.x, pt.y];
      }),
    );
  }, []);
  return (
    <g>
      <path ref={ref} d={ROUTE} fill="none" stroke="none" />
      <g transform="translate(5 9)" fill="#0d1630" opacity="0.2">
        {dots.map(([x, y], i) => (
          <circle
            key={i}
            className="route-dot"
            cx={x}
            cy={y}
            r="4.6"
            filter="url(#sky-blur2)"
            style={{ animationDelay: `${ROUTE_START_MS + i * DOT_STEP_MS}ms` }}
          />
        ))}
      </g>
      {dots.map(([x, y], i) => (
        <circle
          key={i}
          className="route-dot"
          cx={x}
          cy={y}
          r="5.4"
          fill="url(#sky-dot)"
          style={{ animationDelay: `${ROUTE_START_MS + i * DOT_STEP_MS}ms` }}
        />
      ))}
      <g className="sky-in" style={{ animationDelay: "500ms" }}>
        <ellipse
          cx="74"
          cy="368"
          rx="14"
          ry="4"
          fill="#0d1630"
          opacity="0.22"
          filter="url(#sky-blur2)"
        />
        <circle
          cx="70"
          cy="360"
          r="9"
          fill="#fff"
          stroke="#1a2238"
          strokeWidth="4"
        />
      </g>
    </g>
  );
}

/** The destination pin: a front face, a darker side for thickness, a highlight and a shadow that shrinks as it rises. */
function Pin() {
  const body =
    "M0 0 C -12 -15 -22 -29 -22 -42 A 22 22 0 1 1 22 -42 C 22 -29 12 -15 0 0Z";
  return (
    <g transform={`translate(${PIN_AT[0]} ${PIN_AT[1]})`}>
      <g className="pin-shadow-in">
        <ellipse
          className="pin-shadow"
          cx="6"
          cy="4"
          rx="16"
          ry="4.5"
          fill="#0d1630"
          opacity="0.3"
          filter="url(#sky-blur2)"
        />
      </g>
      <g className="pin-drop">
        <g className="pin-float">
          <path d={body} transform="translate(4.5 -1.5)" fill="#9c1f40" />
          <path d={body} fill="url(#sky-pin)" />
          <ellipse
            cx="-9"
            cy="-52"
            rx="6"
            ry="10"
            transform="rotate(-28 -9 -52)"
            fill="#fff"
            opacity="0.42"
          />
          <circle cy="-42" r="8.5" fill="url(#sky-hole)" />
          <circle
            cy="-42"
            r="8.5"
            fill="none"
            stroke="#9c1f40"
            strokeOpacity="0.35"
            strokeWidth="1.5"
          />
        </g>
      </g>
    </g>
  );
}

function Clouds({ dim }: { dim: boolean }) {
  return (
    <div className={clsx("absolute inset-0", dim && "opacity-40")}>
      <div
        className="cloud-drift absolute right-[34%] top-[8%] sm:right-[24%] sm:top-[11%]"
        style={{ "--dur": "110s", "--dx": "-7vw" } as CSSProperties}
      >
        <div className="cloud w-20 sm:w-40" />
      </div>
      <div
        className="cloud-drift absolute right-[5%] top-[33%] hidden sm:block"
        style={{ "--dur": "140s", "--dx": "-5vw" } as CSSProperties}
      >
        <div className="cloud w-20 opacity-90 sm:w-28" />
      </div>
      <div
        className="cloud-drift absolute left-[62%] top-[46%] hidden sm:block"
        style={{ "--dur": "95s", "--dx": "6vw" } as CSSProperties}
      >
        <div className="cloud w-20 opacity-80" />
      </div>
    </div>
  );
}

function Stars() {
  const at = [
    [62, 14],
    [70, 30],
    [78, 8],
    [84, 24],
    [94, 38],
    [56, 6],
    [97, 12],
    [66, 42],
  ];
  return (
    <>
      {at.map(([x, y], i) => (
        <span
          key={i}
          className="star absolute rounded-full bg-[#f3efe0]"
          style={{
            left: `${x}%`,
            top: `${y}%`,
            width: i % 2 ? 3 : 4,
            height: i % 2 ? 3 : 4,
            animationDelay: `${i * 0.7}s`,
          }}
        />
      ))}
    </>
  );
}

function Birds() {
  return (
    <div className="absolute right-[14%] top-[30%] hidden h-14 w-[26%] overflow-hidden lg:block">
      {[
        { top: 8, delay: 0, s: 1 },
        { top: 22, delay: -1.4, s: 0.8 },
        { top: 2, delay: -2.6, s: 0.65 },
      ].map((b, i) => (
        <div
          key={i}
          className="bird-fly absolute inset-x-0"
          style={{ top: b.top, animationDelay: `${b.delay}s` }}
        >
          <svg
            width={26 * b.s}
            height={10 * b.s}
            viewBox="0 0 26 10"
            className="text-ink/55"
          >
            <path
              className="bird-wing"
              d="M1 7 Q 7 1 13 7 Q 19 1 25 7"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              style={{ animationDelay: `${i * 0.2}s` }}
            />
          </svg>
        </div>
      ))}
    </div>
  );
}
