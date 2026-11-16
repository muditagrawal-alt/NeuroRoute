import { motion, useReducedMotion } from "motion/react";
import type { Escalation, PlanDetail, Step } from "../lib/api";
import { fmtMs, KIND_LABEL, STOP_LABEL, TIER_VAR } from "../lib/format";

export interface PathwayState {
  plan: PlanDetail | null;
  initialTier?: string;
  steps: Step[];
  escalations: Escalation[];
  confs?: Record<number, number>;
  done: boolean;
  /** A plan that was never run (dry run): steps stay "planned", nothing is shown as running. */
  planned?: boolean;
  terminated?: string;
  confidence?: number;
  cache?: { kind: string; similarity: number } | null;
  risk?: string;
  complexity?: number;
  arith?: boolean;
}

type Status = "pending" | "running" | "done" | "error";
interface Node { col: number; title: string; sub: string; status: Status; color: string; row?: number }

const COL_W = [150, 160, 176, 150, 150, 190];
const GAP = 30;
/** x positions for the columns actually used, so an unused stage leaves no hole. */
function columns(used: Set<number>) {
  const X: number[] = [];
  let x = 0;
  COL_W.forEach((w, i) => { X[i] = x; if (used.has(i)) x += w + GAP; });
  return { X, WIDTH: Math.max(x - GAP, 400) };
}
const H = 52;
const ROW_GAP = 12;
const short = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

function lanes(t: PathwayState) {
  const plan = t.plan;
  const maxAttempt = t.steps.reduce((m, s) => Math.max(m, s.attempt || 0), 0);
  const n = Math.max(t.escalations.length + 1, maxAttempt + 1, 1);
  const out: { nodes: Node[]; label: string; reason?: string }[] = [];
  for (let a = 0; a < n; a++) {
    const esc = a > 0 ? t.escalations[a - 1] : undefined;
    const tier = a === 0 ? plan?.tier ?? t.initialTier ?? "?" : esc?.to ?? "?";
    const ctx = a === 0 ? plan?.context ?? [] : esc?.add ?? [];
    const at = (kinds: string[]) => t.steps.filter((s) => (s.attempt || 0) === a && kinds.includes(s.kind));
    const st = (m: Step[]): Status => (m.some((s) => s.status === "error") && !m.some((s) => s.status === "ok") ? "error" : m.length ? "done" : "pending");
    const nodes: Node[] = [];
    if (a === 0) {
      nodes.push({ col: 0, title: "Router", status: plan ? "done" : "running", color: "var(--accent)",
        sub: t.risk && t.risk !== "low" ? `risk ${t.risk}` : t.complexity != null ? `complexity ${t.complexity.toFixed(2)}` : "planning" });
    }
    ctx.forEach((k, i) => {
      const m = at([k]);
      const d = m[m.length - 1]?.detail ?? {};
      nodes.push({ col: 1, row: i, title: KIND_LABEL[k] ?? k, status: st(m), color: "var(--series-muted)",
        sub: m.length ? (k === "retrieve" ? `${(d.hits ?? []).length} passages` : fmtMs(m[0].latency_ms)) : t.planned ? "planned" : "queued" });
    });
    const gen = at(["generate", "self_consistency", "repair"]);
    const samples = gen.filter((s) => s.kind === "self_consistency").length;
    nodes.push({ col: 2, status: st(gen), color: TIER_VAR[tier] ?? "var(--accent)",
      title: `${esc?.repair ? "Repair" : samples > 1 || (a === 0 && (plan?.self_consistency ?? 1) > 1) ? "3 samples" : "Generate"}${tier === "?" ? "" : ` · ${tier}`}`,
      sub: gen.length ? `${short(gen[gen.length - 1].model ?? "", 14)} · ${fmtMs(Math.max(...gen.map((s) => s.latency_ms || 0)))}` : t.planned ? "planned" : "queued" });
    const ar = at(["arith_check"]);
    if (ar.length || (a === 0 && t.arith)) {
      const d = ar[ar.length - 1]?.detail ?? {};
      nodes.push({ col: 3, title: "Arithmetic", color: d.n_errors ? "var(--danger)" : "var(--ok)",
        status: ar.length ? (d.n_errors ? "error" : "done") : "pending",
        sub: ar.length ? (d.n_errors ? `${d.n_errors} wrong line${d.n_errors > 1 ? "s" : ""}` : d.checked ? `${d.checked} lines exact` : "nothing to check") : t.planned ? "planned" : "queued" });
    }
    const ver = at(["verify"]);
    if (ver.length || (plan?.verify && !(esc?.repair && !ver.length && t.done))) {
      const d = ver[ver.length - 1]?.detail ?? {};
      nodes.push({ col: 4, title: "Verify · J", status: st(ver), color: "var(--series-muted)",
        sub: ver.length ? (d.score != null ? `score ${(+d.score).toFixed(2)}` : fmtMs(ver[0].latency_ms)) : t.planned ? "planned" : "queued" });
    }
    const next = t.escalations[a];
    const conf = next?.confidence ?? t.confs?.[a] ?? (a === n - 1 && t.done ? t.confidence : undefined);
    if (next) {
      nodes.push({ col: 5, status: "error", color: next.repair ? "var(--warn)" : "var(--danger)",
        title: next.repair ? "Repair" : `Escalate to ${next.to}`, sub: conf != null ? `confidence ${conf.toFixed(2)}` : "low confidence" });
    } else if (a === n - 1 && t.done) {
      const ok = t.terminated === "confident";
      nodes.push({ col: 5, status: "done", color: ok ? "var(--ok)" : "var(--warn)",
        title: STOP_LABEL[t.terminated ?? ""]?.replace("Stopped: ", "Stop: ") ?? t.terminated ?? "Done",
        sub: conf != null ? `confidence ${conf.toFixed(2)}` : "" });
    } else {
      nodes.push({ col: 5, status: "pending", color: "var(--series-muted)", title: "Confidence", sub: conf != null ? conf.toFixed(2) : t.planned ? "planned" : "pending" });
    }
    if (!t.done && !t.planned && a === n - 1) {
      const first = nodes.find((x) => x.status === "pending");
      if (first && plan) first.status = "running";
    }
    out.push({ nodes, label: a === 0 ? "Attempt 1" : `Attempt ${a + 1} · ${esc?.repair ? "repair" : "escalated"}`, reason: esc?.reason });
  }
  return out;
}

export default function PathwayGraph({ state, className = "" }: { state: PathwayState; className?: string }) {
  const reduce = useReducedMotion();
  if (state.cache) {
    state = { ...state, plan: null };
  }
  const ls = state.cache ? [] : lanes(state);
  const { X, WIDTH } = columns(state.cache ? new Set([0, 2, 5]) : new Set(ls.flatMap((l) => l.nodes.map((n) => n.col))));
  let y = 22;
  const drawn = ls.map((lane) => {
    const rows = Math.max(1, lane.nodes.filter((n) => n.col === 1).length);
    const h = rows * (H + ROW_GAP) - ROW_GAP;
    const top = y;
    y += h + 44;
    return { ...lane, top, h };
  });
  const height = state.cache ? 96 : y - 14;

  return (
    <svg viewBox={`0 0 ${WIDTH} ${height}`} className={`h-auto w-full ${className}`} style={{ minWidth: Math.min(WIDTH * 0.72, 720), maxWidth: WIDTH * 1.25 }} role="img"
      aria-label={state.cache ? "Answered from the verified cache" : `Execution pathway with ${ls.length} attempt${ls.length > 1 ? "s" : ""}`}>
      {state.cache && (
        <>
          <Box x={X[0]} y={22} w={COL_W[0]} node={{ col: 0, title: "Router", sub: "cache lookup", status: "done", color: "var(--accent)" }} reduce={!!reduce} i={0} />
          <Edge x1={X[0] + COL_W[0]} y1={48} x2={X[2]} y2={48} on />
          <Box x={X[2]} y={22} w={COL_W[2]} node={{ col: 2, title: "Verified cache", sub: `${state.cache.kind} · ${(+state.cache.similarity).toFixed(3)}`, status: "done", color: "var(--series-muted)" }} reduce={!!reduce} i={1} />
          <Edge x1={X[2] + COL_W[2]} y1={48} x2={X[5]} y2={48} on />
          <Box x={X[5]} y={22} w={COL_W[5]} node={{ col: 5, title: "Cache hit", sub: "0 model calls", status: "done", color: "var(--ok)" }} reduce={!!reduce} i={2} />
        </>
      )}
      {drawn.map((lane, li) => {
        const mid = lane.top + lane.h / 2;
        const pos = (n: Node) => ({ x: X[n.col], y: n.col === 1 ? lane.top + (n.row ?? 0) * (H + ROW_GAP) : mid - H / 2 });
        const main = lane.nodes.filter((n) => n.col !== 1);
        const ctx = lane.nodes.filter((n) => n.col === 1);
        const edges: { x1: number; y1: number; x2: number; y2: number; on: boolean; live: boolean }[] = [];
        for (let i = 0; i < main.length - 1; i++) {
          const a = main[i], b = main[i + 1];
          if (a.col === 0 && ctx.length) continue;
          if (b.col === 2 && ctx.length && a.col !== 0) continue;
          edges.push({ x1: X[a.col] + COL_W[a.col], y1: mid, x2: X[b.col], y2: mid, on: b.status !== "pending", live: b.status === "running" });
        }
        const router = main.find((n) => n.col === 0), gen = main.find((n) => n.col === 2)!;
        ctx.forEach((c) => {
          const p = pos(c);
          if (router) edges.push({ x1: X[0] + COL_W[0], y1: mid, x2: p.x, y2: p.y + H / 2, on: c.status !== "pending", live: c.status === "running" });
          edges.push({ x1: p.x + COL_W[1], y1: p.y + H / 2, x2: X[2], y2: mid, on: gen.status !== "pending", live: gen.status === "running" });
        });
        if (!router && li > 0) {
          const prev = drawn[li - 1];
          const fromX = X[5] + COL_W[5] / 2, fromY = prev.top + prev.h / 2 + H / 2;
          const first = ctx[0] ? pos(ctx[0]) : pos(gen);
          edges.push({ x1: fromX, y1: fromY, x2: first.x, y2: first.y + H / 2, on: true, live: false });
        }
        return (
          <g key={li}>
            <text x={X[li === 0 ? 1 : 2]} y={lane.top - 8} className="fill-[var(--muted)] font-mono text-[10.5px] uppercase tracking-[0.08em]">
              {lane.label}{lane.reason ? `: ${short(lane.reason, 70)}` : ""}
            </text>
            {edges.map((e, i) => <Edge key={i} {...e} />)}
            {lane.nodes.map((n, i) => { const p = pos(n); return <Box key={`${n.col}-${n.row ?? 0}`} x={p.x} y={p.y} w={COL_W[n.col]} node={n} reduce={!!reduce} i={i} />; })}
          </g>
        );
      })}
    </svg>
  );
}

function Edge({ x1, y1, x2, y2, on, live }: { x1: number; y1: number; x2: number; y2: number; on: boolean; live?: boolean }) {
  const mx = (x1 + x2) / 2;
  const d = x2 < x1 ? `M${x1} ${y1} V${(y1 + y2) / 2 + 6} H${x2 - 16} V${y2} H${x2}` : `M${x1} ${y1} C${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
  return <path d={d} fill="none" strokeWidth={1.5} stroke={live ? "var(--accent)" : on ? "var(--line-strong)" : "var(--line)"} className={live ? "edge-live" : undefined} />;
}

function Box({ x, y, w, node, reduce, i }: { x: number; y: number; w: number; node: Node; reduce: boolean; i: number }) {
  const pending = node.status === "pending";
  return (
    <motion.g initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: pending ? 0.55 : 1, y: 0 }} transition={{ duration: 0.3, delay: Math.min(i * 0.04, 0.2) }}>
      <rect x={x} y={y} width={w} height={H} rx={6} fill="var(--surface)" strokeWidth={node.status === "running" ? 1.5 : 1}
        stroke={node.status === "running" ? "var(--accent)" : "var(--line-strong)"} strokeDasharray={pending ? "3 3" : undefined} />
      {!pending && <rect x={x} y={y + 8} width={3} height={H - 16} fill={node.color} />}
      <text x={x + 14} y={y + 22} className="fill-[var(--fg)] text-[13px] font-medium">{short(node.title, Math.floor(w / 7.6))}</text>
      <text x={x + 14} y={y + 39} className={`fill-[var(--muted)] font-mono text-[11px] ${node.status === "running" ? "pulse" : ""}`}>
        {node.status === "running" ? "running" : short(node.sub, Math.floor(w / 7))}
      </text>
    </motion.g>
  );
}
