import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Step:
    kind: str
    tier: str | None = None
    provider: str | None = None
    model: str | None = None
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    shadow_cost_usd: float = 0.0
    status: str = "ok"  # ok | error | skipped
    detail: dict[str, Any] = field(default_factory=dict)
    attempt: int = 0


@dataclass
class Trace:
    id: str = field(default_factory=lambda: "tr_" + uuid.uuid4().hex[:20])
    created_at: float = field(default_factory=time.time)
    preset: str = "auto"
    prompt_preview: str = ""
    features: dict = field(default_factory=dict)
    complexity: float = 0.0
    estimator: str = ""
    risk_level: str = "low"
    risk_reasons: list[str] = field(default_factory=list)
    plan: dict = field(default_factory=dict)
    plan_nodes: list[dict] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    escalations: list[dict] = field(default_factory=list)
    initial_tier: str = ""
    final_tier: str = ""
    confidence: float = 0.0
    confidence_detail: dict = field(default_factory=dict)
    terminated: str = ""
    latency_ms: int = 0
    shadow_cost_usd: float = 0.0
    baseline_cost_usd: float = 0.0
    error: str | None = None
    shield_flags: list[str] = field(default_factory=list)
    cache: dict | None = None  # {"kind": "exact"|"semantic", "similarity": float, "source_trace": id}
    client_ref: str | None = None
    owner: int | None = None  # api key id the request ran under; live events are only sent to its owner

    @property
    def llm_calls(self) -> int:
        return sum(1 for s in self.steps if s.provider and s.status == "ok")

    @property
    def tokens_in(self) -> int:
        return sum(s.tokens_in for s in self.steps)

    @property
    def tokens_out(self) -> int:
        return sum(s.tokens_out for s in self.steps)

    @property
    def providers(self) -> list[str]:
        return sorted({s.provider for s in self.steps if s.provider and s.status == "ok"})

    def add(self, step: Step) -> Step:
        self.steps.append(step)
        self.shadow_cost_usd = round(self.shadow_cost_usd + step.shadow_cost_usd, 8)
        listener = getattr(self, "_listener", None)
        if listener is not None:
            listener("step", {"step": asdict(step), "seq": len(self.steps) - 1})
        return step

    def emit(self, kind: str, payload: dict) -> None:
        listener = getattr(self, "_listener", None)
        if listener is not None:
            listener(kind, payload)

    def summary(self) -> dict:
        """Compact form returned to API clients in the `neuroroute` response field."""
        return {
            "trace_id": self.id,
            "preset": self.preset,
            "complexity": self.complexity,
            "risk": self.risk_level,
            "plan": [f"{n['kind']}:{n['tier']}" if n.get("tier") else n["kind"] for n in self.plan_nodes],
            "rationale": self.plan.get("rationale", []),
            "initial_tier": self.initial_tier,
            "final_tier": self.final_tier,
            "escalations": self.escalations,
            "confidence": self.confidence,
            "terminated": self.terminated,
            "latency_ms": self.latency_ms,
            "llm_calls": self.llm_calls,
            "shadow_cost_usd": self.shadow_cost_usd,
            "baseline_cost_usd": self.baseline_cost_usd,
            "providers": self.providers,
            "estimator": self.estimator,
            "p_correct": self.features.get("p_correct"),
            "plan_detail": {k: self.plan.get(k) for k in ("tier", "context", "verify", "self_consistency",
                                                           "conf_threshold", "reasoning_effort", "lam")},
            "shield": self.shield_flags,
            "cache": self.cache,
            "risk_reasons": self.risk_reasons,
            "confidence_detail": self.confidence_detail,
            "byok": self.features.get("byok"),
        }

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(llm_calls=self.llm_calls, tokens_in=self.tokens_in, tokens_out=self.tokens_out,
                 providers=self.providers)
        return d
