"""Post-answer confidence, cheapest signals first:

1. heuristics — empty / truncated / hedging / suspiciously short answers (free)
2. arithmetic audit — every "expression = result" in the working, recomputed exactly (free,
   tools/arithmetic.py)
3. token logprobs — geometric-mean probability of the answer and of the final-answer span (free on
   providers that return them, e.g. local Ollama models)
4. self-consistency — agreement between n cheap samples
5. cross-family verifier — a model from a different family grades the answer → {score, issues[]}

Signals are combined by a logistic model fitted on benchmark outcomes (artifacts/confidence.json,
written by bench/run_bench.py) so the result approximates P(answer is correct). Without that file a
hand-set combiner is used.
"""

import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

log = logging.getLogger(__name__)

HEDGES = ("i'm not sure", "i am not sure", "i don't know", "i do not know", "cannot determine",
          "can't determine", "not enough information", "unable to", "as an ai", "i cannot provide",
          "it is unclear", "hard to say")
ISSUE_TYPES = ("missing_facts", "math_error", "reasoning_error", "incomplete", "unsafe", "off_topic",
               "hallucination", "format")

VERIFIER_SYSTEM = (
    "You are a strict answer verifier. Judge whether the ANSWER correctly and completely responds to "
    "the QUESTION, using the CONTEXT if given. Check arithmetic and logic step by step silently. "
    "Reply with JSON only: {\"score\": <0.0-1.0 probability the answer is correct>, "
    "\"issues\": [zero or more of " + ", ".join(f'"{i}"' for i in ISSUE_TYPES) + "], "
    "\"note\": \"<one short sentence>\"}"
)


@dataclass
class Verdict:
    score: float
    issues: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class Confidence:
    value: float
    heuristic: float
    agreement: float | None = None
    verifier: Verdict | None = None
    prior: float | None = None
    signals: list[str] = field(default_factory=list)


def heuristic_score(text: str, finish_reason: str | None, complexity: float) -> tuple[float, list[str]]:
    score, signals = 1.0, []
    stripped = text.strip()
    if not stripped:
        return 0.0, ["empty answer"]
    if finish_reason == "length":
        score *= 0.5
        signals.append("truncated (hit max_tokens)")
    lower = stripped.lower()
    if any(h in lower for h in HEDGES):
        score *= 0.6
        signals.append("hedging / refusal language")
    if complexity > 0.5 and len(stripped) < 40 and not re.search(r"answer\s*[:：]", lower):
        score *= 0.8
        signals.append("very short answer for a complex prompt")
    return round(score, 3), signals


def normalize_answer(text: str) -> str:
    """Normalize for self-consistency voting: prefer the final number, else the first line."""
    numbers = re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)
    if numbers:
        try:
            value = Decimal(numbers[-1].replace(",", "")).normalize()
            return format(value, "f") if value else "0"
        except InvalidOperation:
            pass
    first = text.strip().splitlines()[0] if text.strip() else ""
    return re.sub(r"[^a-z0-9 ]", "", first.lower())[:80]


def agreement(answers: list[str]) -> tuple[float, int]:
    """Fraction of samples agreeing with the majority, and the index of a majority answer."""
    keys = [normalize_answer(a) for a in answers]
    winner, count = Counter(keys).most_common(1)[0]
    return count / len(keys), keys.index(winner)


def verifier_messages(question: str, answer: str, context: str | None,
                      images: list[dict] | None = None, audio: list[dict] | None = None) -> list[dict]:
    """Text-only by default; include source media so the verifier doesn't grade multimodal answers blind."""
    body = f"QUESTION:\n{question}\n\n"
    if context:
        body += f"CONTEXT:\n{context[:6000]}\n\n"
    body += f"ANSWER:\n{answer[:6000]}"
    content: str | list = body
    if images or audio:
        content = [{"type": "text", "text": body}, *(images or []), *(audio or [])]
    return [{"role": "system", "content": VERIFIER_SYSTEM}, {"role": "user", "content": content}]


def parse_verdict(text: str) -> Verdict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            score = float(data.get("score", 0.5))
            issues = [i for i in data.get("issues", []) if i in ISSUE_TYPES]
            return Verdict(score=max(0.0, min(1.0, score)), issues=issues, note=str(data.get("note", ""))[:300])
        except (ValueError, TypeError, json.JSONDecodeError):
            pass
    # Unparseable verifier output is weak evidence either way.
    return Verdict(score=0.5, issues=[], note="verifier output not parseable")


_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def final_number(text: str) -> float | None:
    """The number an answer commits to: after the last "answer:" marker if present, else the last one."""
    tail = re.split(r"(?i)(?:final answer|answer)\s*[:：]", text)[-1]
    nums = _NUM.findall(tail) or _NUM.findall(text)
    if not nums:
        return None
    try:
        return float(nums[-1].replace(",", ""))
    except ValueError:
        return None


FEATURES = ["prior", "heuristic", "lp_mean", "lp_answer", "has_lp", "verifier", "has_verifier",
            "agreement", "has_agreement", "arith_ok", "arith_error"]


def signal_features(heuristic: float, prior: float, agreement_frac: float | None, verdict: Verdict | None,
                    logprobs: dict | None = None, arith: bool | None = None) -> dict[str, float]:
    return {
        "prior": prior,
        "heuristic": heuristic,
        "lp_mean": logprobs["mean_prob"] if logprobs else prior,
        "lp_answer": logprobs["answer_prob"] if logprobs else prior,
        "has_lp": 1.0 if logprobs else 0.0,
        "verifier": verdict.score if verdict else 0.5,
        "has_verifier": 1.0 if verdict else 0.0,
        "agreement": agreement_frac if agreement_frac is not None else 1.0,
        "has_agreement": 1.0 if agreement_frac is not None else 0.0,
        "arith_ok": 1.0 if arith is True else 0.0,
        "arith_error": 1.0 if arith is False else 0.0,
    }


class ConfidenceModel:
    """Logistic combiner fitted on benchmark outcomes: P(correct) = σ(b + Σ wᵢ·xᵢ)."""

    def __init__(self, weights: dict[str, float], bias: float, meta: dict | None = None):
        self.weights, self.bias, self.meta = weights, bias, meta or {}

    def predict(self, feats: dict[str, float]) -> float:
        z = self.bias + sum(self.weights.get(k, 0.0) * v for k, v in feats.items())
        return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))

    @classmethod
    def load(cls, path: Path) -> "ConfidenceModel | None":
        if not path.exists():
            return None
        try:
            d = json.loads(path.read_text())
            return cls(d["weights"], d["bias"], d.get("meta"))
        except Exception as e:
            log.warning("could not load confidence model %s: %s", path, e)
            return None


def combine(heuristic: float, prior: float, agreement_frac: float | None, verdict: Verdict | None,
            logprobs: dict | None = None, arith: bool | None = None, model: ConfidenceModel | None = None) -> float:
    """`arith`: result of the arithmetic audit (True all equations right, False one is wrong, None n/a)."""
    if model is not None:
        value = model.predict(signal_features(heuristic, prior, agreement_frac, verdict, logprobs, arith))
        if heuristic == 0:
            value = 0.0
        return round(max(0.0, min(1.0, value)), 3)
    base = prior
    if logprobs:
        base = 0.5 * prior + 0.5 * (0.5 * logprobs["mean_prob"] + 0.5 * logprobs["answer_prob"])
    if agreement_frac is not None:
        base = 0.5 * base + 0.5 * agreement_frac
    if arith is True:
        base = min(1.0, base + 0.05)
    elif arith is False:  # a wrong line in the working usually means a wrong final answer
        base *= 0.5
    value = base * heuristic
    if verdict is not None:
        value = 0.7 * verdict.score + 0.3 * value
    return round(max(0.0, min(1.0, value)), 3)
