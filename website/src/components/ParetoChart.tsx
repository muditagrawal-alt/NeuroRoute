import { motion, useInView, useReducedMotion } from "motion/react";
import { useRef } from "react";
import { bench, FIXED, OURS, type Profile } from "../lib/bench";

const W = 640;
const H = 420;
const PAD = { l: 56, r: 28, t: 20, b: 56 };

const SHORT: Record<string, string> = {
  "fixed-T0": "always small",
  "fixed-T1": "always medium",
  "fixed-T2": "always large",
  "fixed-max": "retrieve + large + verify",
  "nr-eco": "eco",
  "nr-auto": "auto",
  "nr-quality": "quality",
};

// Label side per point, chosen so labels don't collide for either run.
const SIDE: Record<string, "l" | "r"> = {
  "fixed-T0": "r",
  "fixed-T1": "r",
  "fixed-T2": "l",
  "fixed-max": "l",
  "nr-eco": "l",
  "nr-auto": "r",
  "nr-quality": "r",
};

/** Accuracy against cost per correct answer (log scale). Up and to the left is better. */
export default function ParetoChart({ profile }: { profile: Profile }) {
  const ref = useRef<SVGSVGElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.4 });
  const reduce = useReducedMotion();
  const show = inView || !!reduce;

  const c = bench[profile].configs;
  const names = [...FIXED, ...OURS];
  const costs = names.map((n) => c[n].costPerCorrect);
  const xMin = Math.log10(Math.min(...costs) * 0.6);
  const xMax = Math.log10(Math.max(...costs) * 1.6);
  const yMin = 0.65;
  const yMax = 1.0;
  const x = (v: number) => PAD.l + ((Math.log10(v) - xMin) / (xMax - xMin)) * (W - PAD.l - PAD.r);
  const y = (v: number) => PAD.t + (1 - (v - yMin) / (yMax - yMin)) * (H - PAD.t - PAD.b);

  const xTicks = [0.0001, 0.0003, 0.001, 0.003].filter((t) => Math.log10(t) >= xMin && Math.log10(t) <= xMax);
  const yTicks = [0.7, 0.8, 0.9, 1.0];
  const frontier = [...OURS].sort((a, b) => c[a].costPerCorrect - c[b].costPerCorrect);
  const path = frontier.map((n, i) => `${i ? "L" : "M"}${x(c[n].costPerCorrect)},${y(c[n].accuracy)}`).join(" ");
  const spring = { type: "spring" as const, stiffness: 90, damping: 18 };

  return (
    <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img"
      aria-label={`Accuracy against cost per correct answer for the ${profile} run. ${names
        .map((n) => `${SHORT[n]}: ${(c[n].accuracy * 100).toFixed(0)}% at $${c[n].costPerCorrect.toFixed(6)}`)
        .join("; ")}.`}>
      {yTicks.map((t) => (
        <g key={t}>
          <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke="var(--line)" />
          <text x={PAD.l - 12} y={y(t) + 4} textAnchor="end" className="fill-[var(--muted)] font-mono text-[11px]">
            {Math.round(t * 100)}%
          </text>
        </g>
      ))}
      {xTicks.map((t) => (
        <text key={t} x={x(t)} y={H - PAD.b + 22} textAnchor="middle" className="fill-[var(--muted)] font-mono text-[11px]">
          ${t}
        </text>
      ))}
      <text x={(PAD.l + W - PAD.r) / 2} y={H - 10} textAnchor="middle" className="fill-[var(--muted)] text-[12px]">
        Cost per correct answer (log scale)
      </text>

      <motion.path
        d={path}
        fill="none"
        stroke="var(--accent)"
        strokeWidth={2}
        strokeDasharray="1 0"
        initial={reduce ? false : { pathLength: 0, opacity: 0 }}
        animate={show ? { pathLength: 1, opacity: 0.55, d: path } : undefined}
        transition={{ duration: 1.1, delay: 0.9, ease: [0.65, 0, 0.35, 1] }}
      />

      {names.map((n, i) => {
        const ours = (OURS as readonly string[]).includes(n);
        const cx = x(c[n].costPerCorrect);
        const cy = y(c[n].accuracy);
        const side = SIDE[n];
        return (
          <motion.g
            key={n}
            initial={reduce ? false : { opacity: 0 }}
            animate={show ? { opacity: 1 } : undefined}
            transition={{ duration: 0.4, delay: (ours ? 0.6 : 0) + i * 0.08 }}
          >
            <motion.circle
              r={ours ? 7 : 5.5}
              fill={ours ? "var(--accent)" : "var(--muted)"}
              stroke="var(--bg)"
              strokeWidth={2}
              initial={reduce ? false : { cx, cy: H - PAD.b }}
              animate={show ? { cx, cy } : undefined}
              transition={{ ...spring, delay: (ours ? 0.6 : 0) + i * 0.08 }}
            />
            <motion.text
              textAnchor={side === "r" ? "start" : "end"}
              className={`font-mono text-[12px] ${ours ? "fill-[var(--fg)] font-semibold" : "fill-[var(--muted)]"}`}
              initial={reduce ? false : { x: cx + (side === "r" ? 12 : -12), y: cy + 4 }}
              animate={show ? { x: cx + (side === "r" ? 12 : -12), y: cy + 4 } : undefined}
              transition={spring}
            >
              {SHORT[n]}
            </motion.text>
          </motion.g>
        );
      })}
    </svg>
  );
}
