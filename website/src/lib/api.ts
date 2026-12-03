import { byokHeaders, hasByokKeys, syncFreeHeaders, triggerByokFlash } from "./byok";

// Thin client for the gateway. The console authenticates with the session cookie (same origin).
export class ApiError extends Error {
  status: number;
  retryAfter?: number;
  code?: string;
  constructor(status: number, message: string, retryAfter?: number, code?: string) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
    this.code = code;
  }
}

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  const headers: Record<string, string> = { ...byokHeaders() };
  if (opts.body) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(path, {
      method: opts.method ?? (opts.body ? "POST" : "GET"),
      headers,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      credentials: "same-origin",
      signal: opts.signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Can't reach the gateway. Check that it is running.");
  }
  const free = syncFreeHeaders(res);
  if (!res.ok) {
    let detail = await res.text();
    let code: string | undefined;
    let freeFromBody = free;
    try {
      const parsed = JSON.parse(detail).detail;
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        if (typeof parsed.code === "string") code = parsed.code;
        if (typeof parsed.free_calls_limit === "number") {
          freeFromBody = {
            limit: parsed.free_calls_limit,
            used: Number(parsed.free_calls_used ?? parsed.free_calls_limit),
            remaining: Number(parsed.free_calls_remaining ?? 0),
          };
        }
      }
      detail = typeof parsed === "string" ? parsed
        : Array.isArray(parsed) ? parsed.map((d: { msg?: string }) => d.msg).filter(Boolean).join("; ")
        : parsed?.message ?? JSON.stringify(parsed);
    } catch { /* plain text */ }
    if (res.status === 402 || code === "byok_required") {
      triggerByokFlash({ message: detail || "All 5 free hosted calls used — bring your own key (BYOK) to continue.", free: freeFromBody });
    }
    throw new ApiError(res.status, detail || res.statusText, Number(res.headers.get("retry-after")) || undefined, code);
  }
  if (free && free.remaining === 0 && !hasByokKeys() && path === "/v1/chat/completions") {
    triggerByokFlash({ free, message: "5/5 free hosted calls used — add your own API key (BYOK) to continue." });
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
