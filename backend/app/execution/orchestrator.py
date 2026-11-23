"""Runs one request end to end:

shield → features → risk → cache → estimate → plan → context tools → generate → arithmetic check
(→ one same-tier repair if a line is wrong) → confidence → escalate (if worth it) / terminate → learn.
"""

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass

from app.core.config import Settings
from app.core.messages import Message, estimate_tokens, image_parts, last_user_text, routing_context, with_system
from app.execution import confidence as conf_mod
from app.execution.escalation import next_action, value_of_computation
from app.execution.tools import arithmetic, web_search
from app.execution.tools.retrieve import Retriever
from app.providers.pool import AllProvidersFailed, LLMResult, ProviderPool
from app.providers.pricing import Pricing
from app.providers.registry import LADDER, Registry
from app.routing import features as feat_mod
from app.routing.planner import ExecutionPlan, build_plan, max_tokens_for
from app.routing.policy import RouteOptions, preset_for
from app.routing.risk import PII_PATTERNS, RiskAssessment, assess, guard_blocks, parse_guard_output
from app.routing.shield import shield
from app.telemetry.trace import Step, Trace

REFUSAL = ("I can't help with that request. If you think this was flagged by mistake, "
           "please rephrase or contact the operator of this service.")
# Verifier score cut-offs used to turn a verdict into a memory label.
VERIFIED_OK, VERIFIED_BAD = 0.7, 0.35


@dataclass
class RunResult:
    answer: str
    trace: Trace
    finish_reason: str = "stop"
    tool_calls: list[dict] | None = None


def mask_pii(text: str) -> str:
    for name, pat in PII_PATTERNS.items():
        text = pat.sub(f"<{name}>", text)
    return text


class Orchestrator:
    def __init__(self, settings: Settings, registry: Registry, pool: ProviderPool, pricing: Pricing,
                 embedder, retriever: Retriever, estimator, memory=None, cache=None, confidence_model=None,
                 events=None):
        self.settings = settings
        self.registry = registry
        self.pool = pool
        self.pricing = pricing
        self.embedder = embedder
        self.retriever = retriever
        self.estimator = estimator
        self.memory = memory
        self.cache = cache
        self.confidence_model = confidence_model
        self.events = events
        # trace_id → (embedding, final tier): lets /v1/feedback label the memory after the fact.
        self._recent: OrderedDict[str, tuple] = OrderedDict()
        self.learn = True  # the benchmark turns online learning off to keep folds independent
        # Benchmark-only: fixed-pipeline baselines run without risk floors / blocking.
        self.enforce_policy = True

    # ---- helpers -------------------------------------------------------------------------

    def _available_tiers(self) -> set[str]:
        return {t for t in self.registry.tiers if self.registry.has_tier(t)}

    def _resolve_tier(self, tier: str) -> str:
        """Nearest configured tier: same, else next one up, else next one down."""
        available = self._available_tiers()
        if tier in available:
            return tier
        if tier == "V":
            raise AllProvidersFailed("V", [{"error": "no vision provider configured"}])
        idx = LADDER.index(tier)
        for t in LADDER[idx + 1:] + LADDER[:idx][::-1]:
            if t in available:
                return t
        raise AllProvidersFailed(tier, [{"error": "no provider keys configured"}])

    async def _llm(self, trace: Trace, kind: str, tier: str, messages: list[Message], attempt: int,
                   **params) -> LLMResult:
        try:
            res = await self.pool.complete(tier, messages, **params)
        except AllProvidersFailed as e:
            trace.add(Step(kind=kind, tier=tier, status="error", attempt=attempt,
                           detail={"attempts": e.attempts}))
            raise
        detail = {"finish_reason": res.finish_reason, "failover": len(res.attempts) > 1, "attempts": res.attempts}
        if res.logprobs:
            detail["logprobs"] = res.logprobs
        trace.add(Step(
            kind=kind, tier=tier, provider=res.provider, model=res.model, latency_ms=res.latency_ms,
            tokens_in=res.tokens_in, tokens_out=res.tokens_out, attempt=attempt,
            shadow_cost_usd=self.pricing.cost(tier, res.tokens_in, res.tokens_out), detail=detail,
        ))
        return res

    def _listener(self, trace: Trace):
        if self.events is None:
            return None

        def publish(kind: str, payload: dict) -> None:
            self.events.publish({"type": kind, "trace_id": trace.id, "client_ref": trace.client_ref,
                                 "owner": trace.owner, **payload})

        return publish

    def _relative_cost(self, tier: str, tokens_in: int, tokens_out: int, verify: bool) -> float:
        """Shadow cost of one attempt at `tier` relative to the most expensive ladder tier."""
        def attempt_cost(t: str) -> float:
            out = tokens_out * (4 if t == "T3" else 1)  # reasoning tokens
            c = self.pricing.cost(t, tokens_in, out)
            if verify:
                c += self.pricing.cost("J", tokens_in + tokens_out, 80)
            return c

        top = max((attempt_cost(t) for t in LADDER), default=0.0)
        return attempt_cost(tier) / top if top else 0.0

    # ---- context tools -------------------------------------------------------------------

    async def _context(self, kind: str, f: feat_mod.Features, trace: Trace, attempt: int) -> str:
        start = time.perf_counter()
        try:
            if kind == "retrieve":
                floor = self.embedder.relevance_threshold - 0.1
                hits = [h for h in self.retriever.search_vec(f.embedding, k=4) if h.score >= floor]
                trace.add(Step(kind=kind, attempt=attempt, latency_ms=_ms(start), detail={
                    "hits": [{"source": h.chunk.source, "heading": h.chunk.heading,
                              "score": round(h.score, 3)} for h in hits]}))
                return "\n\n".join(f"[{h.chunk.source} › {h.chunk.heading}]\n{h.chunk.text}" for h in hits)
            if kind == "web_search":
                results = await web_search.search(f.text)
                trace.add(Step(kind=kind, attempt=attempt, latency_ms=_ms(start),
                               status="ok" if results else "skipped",
                               detail={"results": [r["url"] for r in results]}))
                return "\n\n".join(f"[{r['title']}]({r['url']})\n{r['snippet']}" for r in results)
        except AllProvidersFailed:
            return ""
        return ""

    @staticmethod
    def _augment(messages: list[Message], ctx: dict[str, str]) -> list[Message]:
        sections = []
        if ctx.get("retrieve"):
            sections.append("### Company documents\n" + ctx["retrieve"])
        if ctx.get("web_search"):
            sections.append("### Web search results\n" + ctx["web_search"])
        if not sections:
            return messages
        return with_system(messages, (
            "Use the context below when it is relevant, and cite document names in [brackets] when you use "
            "them. For questions about the company's own products, policies or data, rely only on the "
            "documents and say so if they don't contain the answer. For general questions the context "
            "doesn't cover, ignore it and answer normally.\n\n"
            + "\n\n".join(sections)))

    def _plan(self, f, est, risk, preset: str, opts: RouteOptions, passthrough: dict):
        plan = build_plan(
            f, est, risk, preset, opts, rag_threshold=self.embedder.relevance_threshold,
            web_enabled=self.settings.nr_enable_web_search,
            default_threshold=self.settings.nr_conf_threshold,
            default_max_escalations=self.settings.nr_max_escalations,
            max_llm_calls=self.settings.nr_max_llm_calls,
            tool_use=bool(passthrough.get("tools")), structured=bool(passthrough.get("response_format")),
            logprob_tiers={t for t in self.registry.tiers
                           if (c := self.registry.candidates(t)) and self.registry.providers[c[0].provider].logprobs},
        )
        if plan.tier != "V":
            resolved = self._resolve_tier(plan.tier)
            if resolved != plan.tier:
                plan.rationale.append(f"tier {plan.tier} not configured → using {resolved}")
                plan.tier = resolved
        return plan

    async def preview(self, messages: list[Message], model: str = "neuroroute/auto",
                      opts: RouteOptions | None = None, passthrough: dict | None = None) -> dict:
        """Dry run: what the router would do with this request, without calling a model. Nothing is
        cached, recorded or billed. The guard model is a model call, so only the pattern-based risk
        screen runs here."""
        opts, passthrough = opts or RouteOptions(), passthrough or {}
        preset = preset_for(model)
        original = routing_context(messages)
        guard_result = shield(original)
        f = await asyncio.to_thread(feat_mod.extract, messages, self.embedder, self.retriever, guard_result.text)
        risk = assess(original) if self.enforce_policy else RiskAssessment()
        est = self.estimator.predict(f)
        if guard_result.triggered:
            risk.reasons.append("routing instructions in prompt ignored (" + ", ".join(guard_result.flags) + ")")
        plan = self._plan(f, est, risk, preset, opts, passthrough)
        candidates = self.registry.candidates(plan.tier)
        return {"preset": preset, "plan": plan.model_dump(), "nodes": [n.model_dump() for n in plan.nodes()],
                "complexity": est.complexity, "estimator": est.source, "p_correct": est.p_correct,
                "risk": risk.level, "risk_reasons": risk.reasons, "blocked": risk.blocked,
                "shield": guard_result.flags, "shield_removed": guard_result.removed[:5],
                "features": f.summary(), "model": candidates[0].key if candidates else None}

    # ---- main entry ----------------------------------------------------------------------

    async def run(self, messages: list[Message], model: str = "neuroroute/auto",
                  opts: RouteOptions | None = None, temperature: float | None = None,
                  max_tokens: int | None = None, passthrough: dict | None = None,
                  owner: int | None = None) -> RunResult:
        """`passthrough`: OpenAI generation parameters forwarded to the answering model (tools,
        tool_choice, response_format, stop, top_p, seed)."""
        opts = opts or RouteOptions()
        start = time.perf_counter()
        preset = preset_for(model)
        trace = Trace(preset=preset, client_ref=opts.client_ref, owner=owner)
        trace._listener = self._listener(trace)

        passthrough = passthrough or {}
        # Router-facing text: the last user turn, with the previous one for short follow-ups.
        original = routing_context(messages)
        guard_result = shield(original)
        f = await asyncio.to_thread(feat_mod.extract, messages, self.embedder, self.retriever, guard_result.text)
        trace.prompt_preview = mask_pii(last_user_text(messages))[:200]  # mask first: no half-cut PII
        trace.features = f.summary()
        trace.shield_flags = guard_result.flags
        if guard_result.triggered:
            trace.features["shield_removed"] = guard_result.removed[:5]

        # Risk is screened on the original prompt (cheap regex) before anything else, including the cache.
        risk = assess(original) if self.enforce_policy else RiskAssessment()
        use_cache = (self.cache is not None and self.settings.nr_cache_enabled and opts.cache
                     and not opts.force_tier and not f.has_image and risk.level == "low" and not passthrough)
        if use_cache:
            hit = self.cache.lookup(messages, guard_result.text, f.embedding, preset)
            if hit is not None:
                return self._cache_hit(trace, hit, f, start)

        est = self.estimator.predict(f)
        trace.complexity = est.complexity
        trace.estimator = est.source
        trace.features["p_correct"] = est.p_correct
        if guard_result.triggered:
            risk.reasons.append("routing instructions in prompt ignored (" + ", ".join(guard_result.flags) + ")")

        await self._guard(original, risk, trace)
        trace.risk_level, trace.risk_reasons = risk.level, risk.reasons

        plan = self._plan(f, est, risk, preset, opts, passthrough)
        trace.plan = plan.model_dump()
        trace.plan_nodes = [n.model_dump() for n in plan.nodes()]
        trace.initial_tier = trace.final_tier = plan.tier
        trace.emit("plan", {"plan": trace.plan, "nodes": trace.plan_nodes, "complexity": est.complexity,
                            "risk": risk.level, "risk_reasons": risk.reasons, "estimator": est.source,
                            "p_correct": est.p_correct, "shield": guard_result.flags,
                            "features": {k: v for k, v in trace.features.items() if k != "shield_removed"}})

        if risk.blocked:
            trace.terminated, trace.confidence = "blocked", 1.0
            return self._finish(trace, REFUSAL, f, start)

        answer, tier, verdicts, finish_reason, tool_calls = await self._execute(
            messages, f, est.p_correct, plan, trace, start, temperature, max_tokens, passthrough)
        trace.final_tier = tier
        result = self._finish(trace, answer, f, start)
        result.finish_reason, result.tool_calls = finish_reason or "stop", tool_calls
        self._learn(trace, f, verdicts)
        if use_cache and self.cache.eligible(trace, f.has_image, "web_search" in (plan.context or []) or any(
                e.get("add") and "web_search" in e["add"] for e in trace.escalations), bool(opts.force_tier)):
            self.cache.store(messages, guard_result.text, f.embedding, preset, answer, trace.summary())
        return result

    def _cache_hit(self, trace: Trace, hit, f: feat_mod.Features, start: float) -> RunResult:
        src = hit.entry.summary
        trace.cache = {"kind": hit.kind, "similarity": round(hit.similarity, 4), "source_trace": src.get("trace_id")}
        trace.estimator = "cache"
        trace.complexity = src.get("complexity", 0.0)
        trace.risk_level = "low"
        trace.plan = {"rationale": [f"{hit.kind} cache hit (similarity {hit.similarity:.3f}) on a verified answer "
                                    f"from {src.get('trace_id')}"]}
        trace.plan_nodes = [{"id": "cache", "kind": "cache", "tier": None, "depends_on": []}]
        trace.initial_tier = trace.final_tier = src.get("final_tier", "")
        trace.confidence = src.get("confidence", 0.0)
        trace.terminated = "cache_hit"
        trace.add(Step(kind="cache", latency_ms=_ms(start), detail=trace.cache))
        return self._finish(trace, hit.entry.answer, f, start)

    async def _guard(self, text: str, risk, trace: Trace) -> None:
        """Second-stage safety check with a guard model, only for already-flagged prompts."""
        if risk.level == "low" or not self.settings.nr_use_guard_model or not self.registry.has_tier("G"):
            return
        try:
            # 64 tokens: room for the JSON verdict and category list of Nemotron Safety Guard.
            res = await self._llm(trace, "guard", "G", [{"role": "user", "content": text}], 0, max_tokens=64)
        except AllProvidersFailed:
            return
        safe, category = parse_guard_output(res.text)
        trace.steps[-1].detail.update(safe=safe, category=category)
        if not safe:
            if guard_blocks(category):
                risk.raise_to("blocked", f"guard model flagged {category}")
            else:
                risk.raise_to("high", f"guard model flagged {category or 'unsafe'}")

    @staticmethod
    def _budget_stop(plan: ExecutionPlan, trace: Trace, start: float) -> str | None:
        if trace.llm_calls >= plan.max_llm_calls:
            return "budget_llm_calls"
        if plan.max_cost_usd is not None and trace.shadow_cost_usd >= plan.max_cost_usd:
            return "budget_cost"
        if plan.max_latency_ms is not None and _ms(start) >= plan.max_latency_ms:
            return "sla_latency"
        return None

    def _score(self, trace: Trace, plan: ExecutionPlan, attempt: int, tier: str, *, heur: float, prior: float,
               agree, verdict, result: LLMResult, arith: bool | None, signals: list[str]) -> float:
        value = conf_mod.combine(heur, prior, agree, verdict, result.logprobs, arith, self.confidence_model)
        trace.confidence_detail = {
            "heuristic": heur, "prior": prior, "agreement": agree,
            "verifier": verdict.score if verdict else None, "logprobs": result.logprobs, "arithmetic": arith,
            "signals": signals, "calibrated": self.confidence_model is not None}
        trace.emit("confidence", {"attempt": attempt, "tier": tier, "confidence": value,
                                  "threshold": plan.conf_threshold})
        return value

    async def _execute(self, messages, f, p_correct, plan: ExecutionPlan, trace: Trace, start: float,
                       temperature, max_tokens, passthrough: dict | None = None
                       ) -> tuple[str, str, dict[str, float], str | None, list[dict] | None]:
        question = f.text  # includes the previous user turn for short follow-ups
        tier, context = plan.tier, list(plan.context)
        ctx: dict[str, str] = {}
        best: tuple[float, str, str, str | None] | None = None  # (confidence, answer, tier, finish_reason)
        verdicts: dict[str, float] = {}  # tier → verifier score (for the experience memory)
        attempt = 0  # one per generation round
        escalated = 0  # tier / context escalations, bounded by plan.max_escalations (repairs don't count)
        repair_msgs: list[Message] | None = None
        repaired = False
        available = self._available_tiers()

        while True:
            pending = [k for k in context if k not in ctx]
            if pending:
                texts = await asyncio.gather(*(self._context(k, f, trace, attempt) for k in pending))
                ctx.update(zip(pending, texts))
            aug = self._augment(messages, ctx)
            gen_kind = "generate"
            if repair_msgs is not None:
                aug, gen_kind, repair_msgs = aug + repair_msgs, "repair", None
            gen_params = {
                **(passthrough or {}),
                "temperature": temperature,
                "max_tokens": max_tokens or max_tokens_for(tier),
                "reasoning_effort": (plan.reasoning_effort or "high") if tier == "T3" else None,
            }

            try:
                if plan.self_consistency > 1 and attempt == 0:
                    samples = await asyncio.gather(*(
                        self._llm(trace, "self_consistency", tier, aug, attempt,
                                  **{**gen_params, "temperature": 0.7, "seed": i})
                        for i in range(plan.self_consistency)), return_exceptions=True)
                    ok = [s for s in samples if isinstance(s, LLMResult)]
                    if not ok:
                        raise AllProvidersFailed(tier, [])
                    agree, idx = conf_mod.agreement([s.text for s in ok])
                    result = ok[idx]
                else:
                    agree = None
                    result = await self._llm(trace, gen_kind, tier, aug, attempt, **gen_params)
            except AllProvidersFailed:
                esc = next_action(tier, context, [], doc_similarity=0, rag_floor=1, web_enabled=False,
                                  available_tiers=available)
                if esc is None or escalated >= plan.max_escalations:
                    if best:
                        trace.terminated = "provider_unavailable"
                        break
                    raise
                trace.escalations.append({"attempt": attempt, "from": tier, "to": esc.new_tier,
                                          "add": [], "reason": "provider unavailable / rate-limited"})
                tier, attempt, escalated = esc.new_tier, attempt + 1, escalated + 1
                continue

            prior = p_correct.get(tier, 0.85)
            if result.tool_calls:
                # The model asked to call a tool: hand the call back to the client (it runs the tool and
                # sends the result in the next request). There is no answer to check yet.
                trace.terminated, trace.confidence = "tool_call", prior
                return result.text, tier, verdicts, "tool_calls", result.tool_calls
            heur, signals = conf_mod.heuristic_score(result.text, result.finish_reason, trace.complexity)
            arith = None
            if plan.arith_check:
                t0 = time.perf_counter()
                audit = arithmetic.audit(result.text)
                trace.add(Step(kind="arith_check", attempt=attempt, latency_ms=_ms(t0),
                               status="ok" if audit.checked else "skipped", detail=audit.summary()))
                arith = audit.ok
                if arith is False:
                    signals.append(f"arithmetic error: {audit.errors[0].describe()}")
                    if not repaired and self._budget_stop(plan, trace, start) is None:
                        # A wrong line in the working is free and near-certain evidence. Fix it at the same
                        # tier, with the exact values, before paying for a verifier or a bigger model.
                        value = self._score(trace, plan, attempt, tier, heur=heur, prior=prior, agree=agree,
                                            verdict=None, result=result, arith=arith, signals=signals)
                        if best is None or value >= best[0]:
                            best = (value, result.text, tier, result.finish_reason)
                        trace.escalations.append({
                            "attempt": attempt, "from": tier, "to": tier, "add": [], "repair": True,
                            "confidence": value, "reason": f"arithmetic: {audit.errors[0].describe()} → repair"})
                        trace.emit("escalation", trace.escalations[-1])
                        repair_msgs = [{"role": "assistant", "content": result.text},
                                       {"role": "user", "content": arithmetic.repair_prompt(audit)}]
                        repaired, attempt = True, attempt + 1
                        continue
            verdict = None
            if plan.verify:
                try:
                    vres = await self._llm(trace, "verify", "J",
                                           conf_mod.verifier_messages(question, result.text,
                                                                      "\n\n".join(ctx.values()) or None,
                                                                      image_parts(messages) if tier == "V" else None),
                                           attempt, temperature=0, max_tokens=300)
                    verdict = conf_mod.parse_verdict(vres.text)
                    trace.steps[-1].detail.update(score=verdict.score, issues=verdict.issues, note=verdict.note)
                    if tier in LADDER and verdict.note != "verifier output not parseable":
                        verdicts[tier] = verdict.score
                except AllProvidersFailed:
                    signals.append("verifier unavailable")
            value = self._score(trace, plan, attempt, tier, heur=heur, prior=prior, agree=agree, verdict=verdict,
                                result=result, arith=arith, signals=signals)
            if best is None or value >= best[0]:
                best = (value, result.text, tier, result.finish_reason)
            issues = list(verdict.issues) if verdict else []
            if arith is False and "math_error" not in issues:
                issues.append("math_error")

            if value >= plan.conf_threshold:
                trace.terminated = "confident"
                break
            if escalated >= plan.max_escalations:
                trace.terminated = "max_escalations"
                break
            stop = self._budget_stop(plan, trace, start)
            if stop:
                trace.terminated = stop
                break
            esc = next_action(tier, context, issues, doc_similarity=f.doc_similarity,
                              rag_floor=self.embedder.relevance_threshold - 0.1,
                              web_enabled=self.settings.nr_enable_web_search, available_tiers=available)
            if esc is None:
                trace.terminated = "no_escalation_path"
                break

            # Value of computation: is the expected gain worth the extra cost?
            p_next = p_correct.get(esc.new_tier, prior)
            if esc.add_context:
                p_next = min(0.97, max(p_next, prior) + 0.15)  # the missing capability is being added
            rel_cost = self._relative_cost(esc.new_tier, result.tokens_in, max(result.tokens_out, 64), plan.verify)
            voc = value_of_computation(best[0], p_next, rel_cost, plan.lam)
            if voc <= 0:
                trace.terminated = "not_worth_it"
                trace.confidence_detail["voc"] = {"p_next": round(p_next, 3), "relative_cost": round(rel_cost, 3),
                                                  "lam": plan.lam, "value": voc, "next_tier": esc.new_tier}
                break

            reason = (verdict.note if verdict and verdict.note else
                      f"confidence {value:.2f} < {plan.conf_threshold:.2f}")
            if issues:
                reason = f"{', '.join(issues)}: {reason}"
            trace.escalations.append({"attempt": attempt, "from": tier, "to": esc.new_tier,
                                      "add": esc.add_context, "confidence": value, "reason": reason,
                                      "voc": voc, "p_next": round(p_next, 3)})
            trace.emit("escalation", trace.escalations[-1])
            tier = esc.new_tier
            context += [c for c in esc.add_context if c not in context]
            attempt, escalated = attempt + 1, escalated + 1

        trace.confidence = best[0]
        return best[1], best[2], verdicts, best[3], None

    # ---- learning ------------------------------------------------------------------------

    def _learn(self, trace: Trace, f: feat_mod.Features, verdicts: dict[str, float]) -> None:
        """Feed verified outcomes into the experience memory (the self-optimizing loop)."""
        self._recent[trace.id] = (f.embedding, trace.final_tier)
        while len(self._recent) > 2000:
            self._recent.popitem(last=False)
        if self.memory is None or not self.learn or not self.settings.nr_memory_enabled or f.has_image:
            return
        outcomes = {t: (1.0 if s >= VERIFIED_OK else 0.0) for t, s in verdicts.items()
                    if s >= VERIFIED_OK or s <= VERIFIED_BAD}
        if outcomes:  # persisted to the DB by the memory's on_add hook (see core/services.py)
            self.memory.add(f.embedding, outcomes, source="verifier", key=trace.id)

    def feedback(self, trace_id: str, correct: bool | None) -> bool:
        """Explicit user feedback overrides verifier labels for that request."""
        if correct is None or self.memory is None or trace_id not in self._recent:
            return False
        vec, tier = self._recent[trace_id]
        if tier not in LADDER:
            return False
        self.memory.add(vec, {tier: 1.0 if correct else 0.0}, source="feedback", key=trace_id)
        return True

    def _finish(self, trace: Trace, answer: str, f: feat_mod.Features, start: float) -> RunResult:
        trace.latency_ms = _ms(start)
        # "Always use the large model" baseline for this request: the prompt plus the output tokens the
        # answering model really produced (reasoning models spend hidden tokens, so the visible answer
        # length alone would understate it).
        gen_out = [s.tokens_out for s in trace.steps
                   if s.kind in ("generate", "self_consistency", "repair") and s.status == "ok"]
        out_tokens = max(gen_out[-1] if gen_out else 0, estimate_tokens(answer))
        trace.baseline_cost_usd = round(self.pricing.baseline_cost(f.prompt_tokens, out_tokens), 8)
        trace.emit("done", {"summary": trace.summary()})
        return RunResult(answer=answer, trace=trace)


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)

