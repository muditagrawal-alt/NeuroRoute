import { motion, useInView, useReducedMotion } from "motion/react";
import { useMemo, useRef, useState } from "react";
import { bench, CONFIGS, type Group, type Profile } from "../lib/bench";
import { fmtMs, fmtPct } from "../lib/format";
import { cx } from "./ui";

const W = 680, H = 420, PAD = { l: 52, r: 24, t: 18, b: 52 };
const COLOR: Record<Group, string> = { fixed: "var(--series-muted)", baseline: "var(--t0)", ours: "var(--accent)" };
const GROUP_LABEL: Record<Group, string> = { fixed: "Fixed pipeline", baseline: "Other routing methods", ours: "NeuroRoute" };

/** Accuracy against cost per correct answer (log scale); up and to the left is better. */
export function ParetoChart({ profile }: { profile: Profile }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.35 });
  const reduce = useReducedMotion();
  const show = inView || !!reduce;
  const [hover, setHover] = useState<string | null>(null);
  const c = bench[profile].configs;
  const pts = CONFIGS.filter((k) => c[k.id]);

  const layout = useMemo(() => {
    const costs = pts.map((k) => c[k.id].costPerCorrect);
    const xMin = Math.log10(Math.min(...costs) * 0.62), xMax = Math.log10(Math.max(...costs) * 1.7);
    const accs = pts.map((k) => c[k.id].accuracy);
    const yMin = Math.floor((Math.min(...accs) - 0.04) * 20) / 20, yMax = 1;
    const x = (v: number) => PAD.l + ((Math.log10(v) - xMin) / (xMax - xMin)) * (W - PAD.l - PAD.r);
    const y = (v: number) => PAD.t + (1 - (v - yMin) / (yMax - yMin)) * (H - PAD.t - PAD.b);
    // Label placement: try right, left, above, below; first spot that overlaps nothing wins.
    const boxes = pts.map((k) => ({ x0: x(c[k.id].costPerCorrect) - 9, x1: x(c[k.id].costPerCorrect) + 9, y0: y(c[k.id].accuracy) - 9, y1: y(c[k.id].accuracy) + 9 }));
    const labels: Record<string, { x: number; y: number; anchor: "start" | "end" }> = {};
    const order = [...pts].sort((a, b) => (a.group === "ours" ? -1 : 1) - (b.group === "ours" ? -1 : 1));
    for (const k of order) {
      const cx0 = x(c[k.id].costPerCorrect), cy0 = y(c[k.id].accuracy), w = k.short.length * 6.7;
      const tries: [number, number, "start" | "end"][] = [[11, 4, "start"], [-11, 4, "end"], [8, -11, "start"], [8, 19, "start"], [-8, -11, "end"], [-8, 19, "end"]];
      let pick = tries[0];
      for (const t of tries) {
        const b = { x0: t[2] === "end" ? cx0 + t[0] - w : cx0 + t[0], x1: t[2] === "end" ? cx0 + t[0] : cx0 + t[0] + w, y0: cy0 + t[1] - 11, y1: cy0 + t[1] + 3 };
        if (b.x0 >= PAD.l && b.x1 <= W - PAD.r && !boxes.some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0)) { pick = t; boxes.push(b); break; }
      }
      labels[k.id] = { x: cx0 + pick[0], y: cy0 + pick[1], anchor: pick[2] };
    }
    const xTicks = [0.0001, 0.0003, 0.001, 0.003].filter((t) => Math.log10(t) > xMin && Math.log10(t) < xMax);
    const yTicks: number[] = [];
    for (let v = Math.ceil(yMin * 10) / 10; v <= 1.0001; v += 0.1) yTicks.push(+v.toFixed(1));
    return { x, y, labels, xTicks, yTicks };
  }, [profile]); // eslint-disable-line react-hooks/exhaustive-deps

  const frontier = pts.filter((k) => k.group === "ours").sort((a, b) => c[a.id].costPerCorrect - c[b.id].costPerCorrect);
  const path = frontier.map((k, i) => `${i ? "L" : "M"}${layout.x(c[k.id].costPerCorrect)},${layout.y(c[k.id].accuracy)}`).join(" ");
  const active = hover ? pts.find((k) => k.id === hover) : null;

  return (
    <div ref={ref} className="relative">
      <div className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-muted">
        {(["ours", "baseline", "fixed"] as Group[]).map((g) => (
          <span key={g} className="inline-flex items-center gap-2"><span className="size-2.5 rounded-full" style={{ background: COLOR[g] }} />{GROUP_LABEL[g]}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img"
        aria-label={`Accuracy against cost per correct answer, ${profile} run. ${pts.map((k) => `${k.label}: ${fmtPct(c[k.id].accuracy)} at $${c[k.id].costPerCorrect.toFixed(6)}`).join("; ")}.`}>
        {layout.yTicks.map((t) => (
          <g key={t}>
            <line x1={PAD.l} x2={W - PAD.r} y1={layout.y(t)} y2={layout.y(t)} stroke="var(--line)" />
            <text x={PAD.l - 10} y={layout.y(t) + 4} textAnchor="end" className="fill-[var(--muted)] font-mono text-[11px]">{Math.round(t * 100)}%</text>
          </g>
        ))}
        {layout.xTicks.map((t) => (
          <text key={t} x={layout.x(t)} y={H - PAD.b + 20} textAnchor="middle" className="fill-[var(--muted)] font-mono text-[11px]">${t}</text>
        ))}
        <text x={(PAD.l + W - PAD.r) / 2} y={H - 8} textAnchor="middle" className="fill-[var(--muted)] text-[12px]">Cost per correct answer, log scale</text>
        <motion.path d={path} fill="none" stroke="var(--accent)" strokeWidth={2} initial={reduce ? false : { pathLength: 0 }} animate={show ? { pathLength: 1, d: path } : undefined} transition={{ duration: 0.9, delay: 0.7 }} />
        {pts.map((k, i) => {
          const px = layout.x(c[k.id].costPerCorrect), py = layout.y(c[k.id].accuracy), lab = layout.labels[k.id];
          return (
            <motion.g key={k.id} initial={reduce ? false : { opacity: 0 }} animate={show ? { opacity: hover && hover !== k.id ? 0.35 : 1 } : undefined} transition={{ duration: 0.3, delay: hover ? 0 : i * 0.07 }}>
              <motion.circle r={k.group === "ours" ? 6.5 : 5} fill={COLOR[k.group]} stroke="var(--surface)" strokeWidth={2}
                initial={reduce ? false : { cx: px, cy: H - PAD.b }} animate={show ? { cx: px, cy: py } : undefined} transition={{ type: "spring", stiffness: 90, damping: 18, delay: hover ? 0 : i * 0.07 }} />
              <motion.text textAnchor={lab.anchor} className={cx("font-mono text-[11.5px]", k.group === "ours" ? "fill-[var(--fg)] font-semibold" : "fill-[var(--muted)]")}
                initial={false} animate={{ x: lab.x, y: lab.y }} transition={{ type: "spring", stiffness: 90, damping: 18 }}>{k.short}</motion.text>
              <circle cx={px} cy={py} r={16} fill="transparent" onMouseEnter={() => setHover(k.id)} onMouseLeave={() => setHover(null)} />
            </motion.g>
          );
        })}
      </svg>
      {active && (
        <div className="pointer-events-none absolute z-10 w-60 rounded-md border border-line-strong bg-surface p-3 text-[13px] shadow-[0_8px_24px_rgb(0_0_0/0.18)]"
          style={{ left: `min(calc(100% - 15rem), ${(layout.x(c[active.id].costPerCorrect) / W) * 100}%)`, top: `calc(${(layout.y(c[active.id].accuracy) / H) * 100}% + 44px)` }}>
          <p className="font-medium">{active.label}</p>
          <p className="mt-0.5 text-muted">{active.what}</p>
          <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 font-mono text-xs">
            <dt className="text-muted">accuracy</dt><dd className="text-right">{fmtPct(c[active.id].accuracy)}</dd>
            <dt className="text-muted">cost / correct</dt><dd className="text-right">${c[active.id].costPerCorrect.toFixed(6)}</dd>
            <dt className="text-muted">median latency</dt><dd className="text-right">{fmtMs(c[active.id].p50)}</dd>
          </dl>
        </div>
      )}
    </div>
  );
}

/** The same data as a table (the accessible, exact view). */
export function BenchTable({ profile, compact = false }: { profile: Profile; compact?: boolean }) {
  const run = bench[profile];
  const rows = CONFIGS.filter((k) => run.configs[k.id]);
  const best = Math.max(...rows.map((k) => run.configs[k.id].accuracy));
  let last: Group | null = null;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead>
          <tr className="text-xs text-muted">
            <th className="pb-2 font-normal">Configuration</th>
            <th className="pb-2 text-right font-normal">Accuracy</th>
            <th className="pb-2 text-right font-normal">Cost / correct</th>
            <th className="pb-2 text-right font-normal">Median latency</th>
            {!compact && <th className="pb-2 text-right font-normal">p95 latency</th>}
            {!compact && <th className="pb-2 text-right font-normal">Model calls</th>}
            {!compact && <th className="pb-2 text-right font-normal">Without docs tasks</th>}
          </tr>
        </thead>
        <tbody className="tabular">
          {rows.map((k) => {
            const r = run.configs[k.id];
            const divider = last !== k.group;
            last = k.group;
            return (
              <tr key={k.id} className={cx(divider ? "border-t border-line-strong" : "border-t border-line", k.group === "ours" && "bg-accent-soft")}>
                <td className="py-2.5 pl-2 pr-4">
                  <span className="inline-flex items-center gap-2"><span className="size-2 rounded-full" style={{ background: COLOR[k.group] }} />{k.label}</span>
                  {!compact && <span className="block pl-4 text-xs text-muted">{k.what}</span>}
                </td>
                <td className={cx("py-2.5 text-right font-mono", r.accuracy === best && "font-semibold")}>{fmtPct(r.accuracy)}</td>
                <td className="py-2.5 text-right font-mono">${r.costPerCorrect.toFixed(6)}</td>
                <td className="py-2.5 text-right font-mono">{fmtMs(r.p50)}</td>
                {!compact && <td className="py-2.5 text-right font-mono">{fmtMs(r.p95)}</td>}
                {!compact && <td className="py-2.5 text-right font-mono">{r.callsPerRequest?.toFixed(2) ?? "–"}</td>}
                {!compact && <td className="py-2.5 pr-2 text-right font-mono">{fmtPct(run.nonRag[k.id]?.accuracy, 1)}</td>}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export const RUN_NOTE: Record<Profile, string> = {
  local: "Ollama on an Apple M4 laptop: qwen3.5 2B, qwen2.5 7B, qwen3.5 9B; gemma4 12B verifies.",
  cloud: "Groq, Gemini and NVIDIA free tiers: gpt-oss 20B, qwen3.8 27B, gpt-oss 120B; Gemini Flash-Lite verifies.",
};
