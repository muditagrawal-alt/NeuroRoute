// Thin client for the gateway. The console authenticates with the session cookie (same origin).
export class ApiError extends Error {
  status: number;
  retryAfter?: number;
  constructor(status: number, message: string, retryAfter?: number) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method: opts.method ?? (opts.body ? "POST" : "GET"),
      headers: opts.body ? { "Content-Type": "application/json" } : undefined,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      credentials: "same-origin",
      signal: opts.signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Can't reach the gateway. Check that it is running.");
  }
  if (!res.ok) {
    let detail = await res.text();
    try {
      const parsed = JSON.parse(detail).detail;
      detail = typeof parsed === "string" ? parsed
        : Array.isArray(parsed) ? parsed.map((d: { msg?: string }) => d.msg).filter(Boolean).join("; ")
        : parsed?.message ?? JSON.stringify(parsed);
    } catch { /* plain text */ }
    throw new ApiError(res.status, detail || res.statusText, Number(res.headers.get("retry-after")) || undefined);
  }
  return res.json() as Promise<T>;
}

export interface User { id: number; email: string; name: string; role: "admin" | "member"; disabled?: boolean; avatar?: string | null; created_at: string }
export interface Step {
  kind: string; tier: string | null; provider?: string | null; model: string | null; latency_ms: number;
  tokens_in: number; tokens_out: number; shadow_cost_usd: number; attempt: number; status: string;
  detail: Record<string, any>;
}
export interface Escalation { attempt: number; from: string; to: string; add?: string[]; repair?: boolean; confidence?: number; reason: string }
export interface Summary {
  trace_id: string; preset: string; complexity: number; risk: string; plan: string[]; rationale: string[];
  initial_tier: string; final_tier: string; escalations: Escalation[]; confidence: number; terminated: string;
  latency_ms: number; llm_calls: number; shadow_cost_usd: number; baseline_cost_usd: number; estimator: string;
  p_correct?: Record<string, number> | null; plan_detail?: PlanDetail; shield?: string[]; cache?: { kind: string; similarity: number } | null;
  risk_reasons?: string[]; confidence_detail?: Record<string, any>;
}
export interface PlanDetail { tier: string; context: string[]; verify: boolean; self_consistency: number; conf_threshold: number; arith_check?: boolean }
export interface TraceRow {
  id: string; created_at: string; preset: string; prompt_preview: string; complexity: number; estimator: string;
  risk_level: string; risk_reasons: string[]; plan: PlanDetail & { rationale?: string[] }; plan_nodes: { kind: string; tier: string | null }[];
  initial_tier: string; final_tier: string; escalations: Escalation[]; confidence: number; confidence_detail: Record<string, any>;
  terminated: string; latency_ms: number; llm_calls: number; shadow_cost_usd: number; baseline_cost_usd: number;
  features: Record<string, any>; steps?: Step[]; feedback_correct?: boolean | null;
}
