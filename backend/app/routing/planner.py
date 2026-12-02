"""Builds the per-request execution plan. Rules are deterministic and explainable; the learned
parts live in the estimator, the confidence model and (later) the bandit."""

from pydantic import BaseModel, Field

from app.providers.registry import LADDER
from app.routing.estimator import Estimate, tier_for
from app.routing.features import Features
from app.routing.policy import PRESETS, RouteOptions
from app.routing.risk import RiskAssessment

CONTEXT_KINDS = ("retrieve", "web_search")


class PlanNode(BaseModel):
    id: str
    kind: str
    tier: str | None = None
    depends_on: list[str] = Field(default_factory=list)


class ExecutionPlan(BaseModel):
    preset: str
    tier: str
    context: list[str] = Field(default_factory=list)
    verify: bool = False
    # Re-check every equation in the answer's working with exact arithmetic (free); repair once if wrong.
    arith_check: bool = False
    self_consistency: int = 1
    reasoning_effort: str | None = None
    max_tokens: int = 1024
    conf_threshold: float = 0.75
    max_escalations: int = 2
    max_llm_calls: int = 8
    max_cost_usd: float | None = None
    max_latency_ms: int | None = None
    lam: float = 0.2
    rationale: list[str] = Field(default_factory=list)
    guard: bool = False

    def nodes(self) -> list[PlanNode]:
        nodes = [PlanNode(id="guard", kind="guard")] if self.guard else []
        ctx_ids = []
        for kind in self.context:
            nodes.append(PlanNode(id=kind, kind=kind, depends_on=["guard"] if self.guard else []))
            ctx_ids.append(kind)
        gen_kind = "self_consistency" if self.self_consistency > 1 else "generate"
        nodes.append(PlanNode(id="generate", kind=gen_kind, tier=self.tier,
                              depends_on=ctx_ids or (["guard"] if self.guard else [])))
        last = "generate"
        if self.arith_check:
            nodes.append(PlanNode(id="arith_check", kind="arith_check", depends_on=["generate"]))
            last = "arith_check"
        if self.verify:
            nodes.append(PlanNode(id="verify", kind="verify", tier="J", depends_on=[last]))
        return nodes


def max_tokens_for(tier: str) -> int:
    return {"T3": 4096, "T2": 2048}.get(tier, 1024)


def shift_tier(tier: str, by: int) -> str:
    if tier not in LADDER:
        return tier
    return LADDER[max(0, min(len(LADDER) - 1, LADDER.index(tier) + by))]


def max_tier(a: str, b: str | None) -> str:
    if not b or a not in LADDER or b not in LADDER:
        return a
    return a if LADDER.index(a) >= LADDER.index(b) else b


def build_plan(f: Features, est: Estimate, risk: RiskAssessment, preset: str, opts: RouteOptions,
               *, rag_threshold: float, web_enabled: bool, default_threshold: float,
               default_max_escalations: int, max_llm_calls: int, tool_use: bool = False,
               structured: bool = False, logprob_tiers: set[str] | None = None,
               guard_enabled: bool = False) -> ExecutionPlan:
    """`logprob_tiers`: tiers whose model returns token probabilities (None = all). Where it doesn't, the
    only evidence about an unverified answer is the prior, so borderline requests are verified sooner."""
    cfg = PRESETS[preset]
    why: list[str] = [f"complexity {est.complexity:.2f} ({est.source}): " + "; ".join(est.reasons)]
    threshold = opts.quality_floor if opts.quality_floor is not None else (
        cfg["conf_threshold"] if preset != "auto" else default_threshold)
    max_esc = opts.max_escalations if opts.max_escalations is not None else (
        cfg["max_escalations"] if preset != "auto" else default_max_escalations)

    start = tier_for(est.p_correct, cfg["target"])
    why.append(f"cheapest tier with P(correct) ≥ {cfg['target']:.2f}: {start} "
               f"(P = {est.p_correct.get(start, 0):.2f})")
    tier = shift_tier(start, cfg["tier_shift"])
    if cfg["tier_shift"]:
        why.append(f"preset '{preset}' shifts tier → {tier}")
    if risk.min_tier and max_tier(tier, risk.min_tier) != tier:
        tier = max_tier(tier, risk.min_tier)
        why.append(f"risk '{risk.level}' sets minimum tier {tier}")
    if tool_use and tier == "T0":
        tier = "T1"
        why.append("tool calling → at least T1 (small models pick tools and arguments unreliably)")

    context = []
    if f.doc_similarity >= rag_threshold:
        context.append("retrieve")
        why.append(f"matches company docs (sim {f.doc_similarity:.2f}) → retrieval")
    if f.needs_fresh and web_enabled and not tool_use:  # an agent with its own tools decides its searches
        context.append("web_search")
        why.append("needs fresh information → web search")
    arith_check = f.math_score >= 0.35 and not f.has_code and not (tool_use or structured)
    if arith_check:
        why.append("arithmetic detected → exact check of the answer's working (one repair if wrong)")

    reasoning_effort = None
    if tier == "T3":
        reasoning_effort = "high" if est.complexity >= 0.85 else "medium"
        why.append(f"reasoning budget: {reasoning_effort}")

    if f.has_image or f.has_audio:
        tier = "V"
        modalities = ", ".join(m for m, present in (("image", f.has_image), ("audio", f.has_audio)) if present)
        why.append(f"{modalities} input → multimodal model")

    if cfg["verify"] == "always":
        verify = True
    elif cfg["verify"] == "risk_only":
        verify = risk.force_verify
    else:
        p = est.p_correct.get(tier, 0.8)
        blind = logprob_tiers is not None and tier not in logprob_tiers
        verify = risk.force_verify or p < threshold + (0.2 if blind else 0.1)
        if verify and not risk.force_verify:
            why.append(f"borderline (P(correct@{tier})={p:.2f}"
                       + (", no token probabilities from this model" if blind else "") + ") → verify")
    if risk.force_verify:
        why.append(f"risk '{risk.level}' → mandatory verification")

    if opts.context is not None:
        context = [c for c in opts.context if c in CONTEXT_KINDS]
        why.append(f"context tools set by request: {context or 'none'}")
    if opts.arith_check is not None:
        arith_check = opts.arith_check
    if opts.verify is not None and not (risk.force_verify and not opts.verify):
        verify = opts.verify
        why.append(f"verification {'on' if verify else 'off'} by request")

    self_consistency = 1
    if (tier == "T0" and verify and not context and opts.max_latency_ms is None and not opts.force_tier
            and opts.verify is None and not (tool_use or structured)):
        # Three cheap samples often beat one jump to a bigger model for short answers.
        self_consistency = 3
        why.append("cheap tier + uncertain → self-consistency ×3")

    if opts.max_latency_ms and opts.max_latency_ms < 1500 and not risk.force_verify:
        verify, self_consistency = False, 1
        context = [c for c in context if c != "web_search"]
        why.append(f"tight latency SLA ({opts.max_latency_ms} ms) → skip verification and web search")

    if opts.force_tier:
        if (f.has_image or f.has_audio) and opts.force_tier != "V":
            why.append(f"forced tier {opts.force_tier} ignored: multimodal input requires V")
            tier = "V"
        else:
            tier = opts.force_tier
            why.append(f"forced tier {tier}")

    return ExecutionPlan(
        preset=preset, tier=tier, context=context, verify=verify, arith_check=arith_check,
        self_consistency=self_consistency,
        reasoning_effort=reasoning_effort, max_tokens=max_tokens_for(tier),
        conf_threshold=threshold, max_escalations=max_esc, max_llm_calls=max_llm_calls,
        max_cost_usd=opts.max_cost_usd, max_latency_ms=opts.max_latency_ms,
        lam=0.0 if risk.force_verify else cfg["lam"], rationale=why,
        guard=guard_enabled and risk.level not in ("low", "blocked"),
    )
