export const fmtUsd = (v: number | null | undefined) =>
  v == null ? "–" : v === 0 ? "$0" : v < 0.01 ? "$" + v.toPrecision(3) : "$" + v.toFixed(2);
export const fmtMs = (v: number | null | undefined) =>
  v == null ? "–" : v >= 10_000 ? (v / 1000).toFixed(0) + " s" : v >= 1000 ? (v / 1000).toFixed(2) + " s" : Math.round(v) + " ms";
export const fmtPct = (v: number | null | undefined, digits = 0) => (v == null ? "–" : (100 * v).toFixed(digits) + "%");
export const fmtInt = (v: number | null | undefined) => (v == null ? "–" : v.toLocaleString("en-US"));
export const timeAgo = (iso: string) => {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86_400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
};
export const TIERS = ["T0", "T1", "T2", "T3"] as const;
export const TIER_VAR: Record<string, string> = { T0: "var(--t0)", T1: "var(--t1)", T2: "var(--t2)", T3: "var(--t3)", V: "var(--accent)", J: "var(--series-muted)" };
export const TIER_NAME: Record<string, string> = { T0: "Small", T1: "Medium", T2: "Large", T3: "Reasoning", V: "Vision", J: "Verifier" };
export const KIND_LABEL: Record<string, string> = {
  retrieve: "Retrieve documents", web_search: "Web search", generate: "Generate", repair: "Repair",
  arith_check: "Arithmetic check", self_consistency: "Self-consistency", verify: "Verify", guard: "Guard", cache: "Verified cache",
};
export const STOP_LABEL: Record<string, string> = {
  confident: "Confident", not_worth_it: "Stopped: not worth more compute", max_escalations: "Stopped: escalation limit",
  budget_llm_calls: "Stopped: call budget", budget_cost: "Stopped: cost budget", sla_latency: "Stopped: latency limit",
  no_escalation_path: "Stopped: top tier reached", provider_unavailable: "Stopped: providers unavailable",
  blocked: "Refused", cache_hit: "Cache hit", tool_call: "Tool call returned",
};
