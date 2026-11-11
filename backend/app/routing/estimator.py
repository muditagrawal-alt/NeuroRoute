"""Complexity estimator: predicts P(correct | tier) and the cheapest tier likely to answer correctly.

Default: the experience memory (kNN over past outcomes, see memory.py) on top of a transparent
heuristic prior, so the gateway works from the first request and improves as outcomes come in.
A trained scikit-learn classifier (artifacts/estimator.joblib) is also supported.
"""

import logging
import math
from dataclasses import dataclass
from pathlib import Path

from app.providers.registry import LADDER
from app.routing.features import Features

log = logging.getLogger(__name__)

# Rough "capability" of each tier on a 0–1 complexity scale (calibrated on the benchmark later).
TIER_CAPABILITY = {"T0": 0.38, "T1": 0.62, "T2": 0.82, "T3": 0.95}


@dataclass
class Estimate:
    complexity: float
    tier: str
    p_correct: dict[str, float]
    source: str
    reasons: list[str]


def _p_correct_from_complexity(c: float) -> dict[str, float]:
    return {t: round(1 / (1 + math.exp(-12 * (cap - c))), 3) for t, cap in TIER_CAPABILITY.items()}


def tier_for(p_correct: dict[str, float], target: float = 0.8) -> str:
    """Cheapest tier expected to reach the target. If none does, the cheapest tier with the best
    expected accuracy: when past outcomes say bigger tiers don't help on requests like this one,
    paying for them buys nothing (confidence-driven escalation still applies afterwards)."""
    for t in LADDER:
        if p_correct[t] >= target:
            return t
    best = max(p_correct[t] for t in LADDER)
    return next(t for t in LADDER if p_correct[t] >= best - 0.01)


class HeuristicEstimator:
    source = "heuristic"

    def predict(self, f: Features) -> Estimate:
        score, reasons = 0.12, []
        if f.prompt_tokens > 300:
            score += min(0.15, f.prompt_tokens / 4000)
            reasons.append(f"long prompt ({f.prompt_tokens} tok)")
        if f.has_code:
            score += 0.25
            reasons.append("code detected")
        if f.math_score > 0.2:
            score += 0.3 * f.math_score
            reasons.append(f"math signals ({f.math_score:.2f})")
        if f.multi_step:
            score += 0.2
            reasons.append("multi-step problem")
        if f.reasoning_hits:
            score += min(0.3, 0.12 * f.reasoning_hits)
            reasons.append(f"reasoning keywords ×{f.reasoning_hits}")
        if f.n_turns > 3:
            score += 0.05
            reasons.append("long conversation")
        if f.simple_hits and not (f.has_code or f.multi_step):
            score -= 0.15
            reasons.append("simple task keywords")
        c = round(max(0.0, min(1.0, score)), 3)
        p = _p_correct_from_complexity(c)
        return Estimate(complexity=c, tier=tier_for(p), p_correct=p, source=self.source,
                        reasons=reasons or ["no complexity signals"])


class LearnedEstimator:
    """Wraps a scikit-learn-compatible classifier whose classes are tier names."""

    source = "learned"

    def __init__(self, model):
        self.model = model

    def predict(self, f: Features) -> Estimate:
        probs = self.model.predict_proba([f.vector()])[0]
        dist = dict(zip(self.model.classes_, probs))
        # P(tier t is enough) = P(cheapest sufficient tier <= t)
        p_correct, cum = {}, 0.0
        for t in LADDER:
            cum += float(dist.get(t, 0.0))
            p_correct[t] = round(cum, 3)
        c = round(sum(LADDER.index(t) * float(p) for t, p in dist.items() if t in LADDER) / 3, 3)
        top = max(dist, key=dist.get)
        return Estimate(complexity=c, tier=tier_for(p_correct), p_correct=p_correct, source=self.source,
                        reasons=[f"learned model: most likely sufficient tier {top} ({dist[top]:.0%})"])


def complexity_from(p_correct: dict[str, float]) -> float:
    """0 when every tier is expected to succeed, 1 when none is."""
    return round(min(1.0, max(0.0, sum(1 - p_correct[t] for t in LADDER) / 2)), 3)


class MemoryEstimator:
    """Experience memory (kNN over verified outcomes) with the heuristic as a Bayesian prior."""

    source = "memory"

    def __init__(self, memory, fallback=None, min_support: float = 0.3):
        self.memory = memory
        self.fallback = fallback or HeuristicEstimator()
        self.min_support = min_support
        self.exclude_keys: set[str] | None = None  # benchmark cross-validation hides the test fold

    def predict(self, f: Features) -> Estimate:
        prior = self.fallback.predict(f)
        mem = self.memory.estimate(f.embedding, prior.p_correct, self.exclude_keys)
        if mem is None or mem.support < self.min_support:
            prior.reasons.append("memory: no close past requests yet → heuristic prior")
            return prior
        p = mem.p_correct
        return Estimate(complexity=complexity_from(p), tier=tier_for(p), p_correct=p, source="memory+heuristic",
                        reasons=[mem.describe()] + [r for r in prior.reasons if r != "no complexity signals"])


def load_estimator(artifacts_dir: Path, memory=None):
    path = artifacts_dir / "estimator.joblib"
    if path.exists():
        try:
            import joblib

            return LearnedEstimator(joblib.load(path))
        except Exception as e:
            log.warning("could not load learned estimator (%s); using heuristic", e)
    if memory is not None:
        return MemoryEstimator(memory)
    return HeuristicEstimator()
