import { motion } from "motion/react";
import type { PathwayState } from "../components/PathwayGraph";
import { Tag, TierTag } from "../components/ui";
import type { Step, Summary, TraceRow } from "../lib/api";
import { fmtMs, fmtUsd, KIND_LABEL, STOP_LABEL, TIER_VAR, TIERS } from "../lib/format";

const TARGET: Record<string, number> = { eco: 0.7, auto: 0.8, quality: 0.9 };
export const riskTone = (r?: string) => (r === "low" || !r ? "ok" : r === "elevated" ? "warn" : "danger") as "ok" | "warn" | "danger";

export interface Decision { complexity?: number; risk?: string; risk_reasons?: string[]; estimator?: string; p_correct?: Record<string, number> | null; shield?: string[]; rationale?: string[]; start_tier?: string }

export function DecisionPanel({ d, preset }: { d: Decision | null; preset: string }) {
  if (!d) return <p className="text-sm text-muted">Run a request to see how it was routed.</p>;
  const p = d.p_correct ?? {};
  const target = TARGET[preset] ?? 0.8;
  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap gap-2">
        <Tag tone={riskTone(d.risk)}>risk: {d.risk ?? "low"}</Tag>
        <Tag>estimator: {d.estimator ?? "–"}</Tag>
        {d.complexity != null && <Tag>complexity {d.complexity.toFixed(2)}</Tag>}
        {(d.shield ?? []).map((f) => <Tag key={f} tone="accent">RouteShield: {f}</Tag>)}
      </div>
      {!!d.risk_reasons?.length && <ul className="grid gap-1 text-sm text-muted">{d.risk_reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
      {TIERS.some((t) => p[t] != null) && (
        <div>
          <div className="mb-2 flex justify-between text-xs text-muted"><span>P(correct) per tier</span><span className="font-mono">target {target.toFixed(2)}</span></div>
          <div className="grid gap-2">
            {TIERS.filter((t) => p[t] != null).map((t) => (
              <div key={t} className="grid grid-cols-[2rem_1fr_2.5rem] items-center gap-2 font-mono text-xs">
                <span className={t === d.start_tier ? "font-semibold" : "text-muted"}>{t}</span>
                <div className="relative h-2 bg-surface-2">
                  <motion.div className="h-full" style={{ background: TIER_VAR[t] }} initial={{ width: 0 }} animate={{ width: `${p[t] * 100}%` }} transition={{ duration: 0.5 }} />
                  <span className="absolute inset-y-[-3px] w-px bg-fg" style={{ left: `${target * 100}%` }} />
                </div>
                <span className="text-right">{p[t].toFixed(2)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
      {!!d.rationale?.length && (
        <div>
          <p className="mb-2 text-xs text-muted">Why this pathway</p>
          <ol className="grid gap-2 text-sm leading-relaxed">{d.rationale.map((r, i) => <li key={i} className="grid grid-cols-[1.25rem_1fr] gap-1"><span className="font-mono text-xs text-muted">{i + 1}</span>{r}</li>)}</ol>
        </div>
      )}
    </div>
  );
}

export function StepsTable({ steps }: { steps: Step[] }) {
  if (!steps.length) return <p className="p-5 text-sm text-muted">No model or tool steps.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-left text-sm">
        <thead><tr className="text-xs text-muted">{["Step", "Tier", "Model", "Latency", "Tokens in / out", "Cost", "Detail"].map((h, i) => <th key={h} className={`px-5 py-2.5 font-normal ${i >= 3 && i <= 5 ? "text-right" : ""}`}>{h}</th>)}</tr></thead>
        <tbody>
          {steps.map((s, i) => {
            const d = s.detail ?? {}, bits: string[] = [];
            if (d.score != null) bits.push(`verifier ${(+d.score).toFixed(2)}`);
            if (d.issues?.length) bits.push(d.issues.join(", "));
            if (d.hits) bits.push(d.hits.map((h: any) => `${h.source} (${(+h.score).toFixed(2)})`).join(", "));
            if (d.checked != null) bits.push(d.n_errors ? d.errors.join("; ") : `${d.checked} lines exact`);
            if (d.logprobs) bits.push(`p(answer) ${(+d.logprobs.answer_prob).toFixed(2)}`);
            if (d.failover) bits.push("failed over");
            if (s.status !== "ok") bits.push(s.status);
            return (
              <tr key={i} className="border-t border-line">
                <td className="px-5 py-2.5">{KIND_LABEL[s.kind] ?? s.kind}{s.attempt > 0 && <span className="ml-2 font-mono text-xs text-muted">attempt {s.attempt + 1}</span>}</td>
                <td className="px-5 py-2.5"><TierTag tier={s.tier} /></td>
                <td className="px-5 py-2.5 font-mono text-xs">{s.model ?? "–"}</td>
                <td className="px-5 py-2.5 text-right font-mono text-xs">{fmtMs(s.latency_ms)}</td>
                <td className="px-5 py-2.5 text-right font-mono text-xs">{s.tokens_in || 0} / {s.tokens_out || 0}</td>
                <td className="px-5 py-2.5 text-right font-mono text-xs">{fmtUsd(s.shadow_cost_usd)}</td>
                <td className="max-w-[280px] truncate px-5 py-2.5 text-xs text-muted" title={bits.join(" · ")}>{bits.join(" · ")}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function Kpis({ s }: { s: Pick<Summary, "final_tier" | "confidence" | "latency_ms" | "shadow_cost_usd" | "baseline_cost_usd" | "llm_calls" | "terminated" | "escalations"> }) {
  const save = s.baseline_cost_usd ? 1 - s.shadow_cost_usd / s.baseline_cost_usd : null;
  const items: [string, React.ReactNode][] = [
    ["Final tier", <TierTag tier={s.final_tier} />], ["Confidence", s.confidence?.toFixed(2) ?? "–"], ["Latency", fmtMs(s.latency_ms)],
    ["Cost", fmtUsd(s.shadow_cost_usd)], ["vs. always large", save == null ? "–" : `${save >= 0 ? "−" : "+"}${Math.abs(Math.round(save * 100))}%`],
    ["Model calls", s.llm_calls], ["Escalations", (s.escalations ?? []).filter((e) => !e.repair).length], ["Outcome", STOP_LABEL[s.terminated] ?? s.terminated],
  ];
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-4">
      {items.map(([k, v]) => <div key={k} className="bg-surface px-4 py-3"><dt className="text-xs text-muted">{k}</dt><dd className="mt-1 font-mono text-sm">{v}</dd></div>)}
    </dl>
  );
}

export const traceToPathway = (t: TraceRow): PathwayState => ({
  plan: t.plan?.tier ? t.plan : null, initialTier: t.initial_tier, steps: t.steps ?? [], escalations: t.escalations ?? [], done: true,
  terminated: t.terminated, confidence: t.confidence, risk: t.risk_level, complexity: t.complexity,
  cache: t.terminated === "cache_hit" ? ((t.steps ?? []).find((s) => s.kind === "cache")?.detail as any) ?? { kind: "exact", similarity: 1 } : null,
  arith: (t.steps ?? []).some((s) => s.kind === "arith_check"),
});
export const traceToDecision = (t: TraceRow): Decision => ({
  complexity: t.complexity, risk: t.risk_level, risk_reasons: t.risk_reasons, estimator: t.estimator, p_correct: t.features?.p_correct,
  rationale: t.plan?.rationale, start_tier: t.initial_tier,
});
