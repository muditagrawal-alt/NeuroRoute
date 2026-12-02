"""Cheap, deterministic request features (<10 ms) used by the estimator, risk check and planner."""

import re
from dataclasses import asdict, dataclass, field

import numpy as np

from app.core.messages import Message, all_text, estimate_tokens, has_audio, has_image, routing_context

CODE_RE = re.compile(r"```|\bdef |\bclass |\bfunction\b|=>|\bSELECT\b|\bimport \w|Traceback|;\s*$|\{\s*$",
                     re.IGNORECASE | re.MULTILINE)
MATH_SYMBOLS_RE = re.compile(r"[=+\-*/^√∑∫%<>]")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
MATH_WORDS = ("calculate", "compute", "solve", "how many", "how much", "percent", "probability",
              "equation", "integral", "derivative", "average", "ratio", "interest", "total cost",
              "km/h", "mph", "per hour", "remainder", "sum of")
REASONING_WORDS = ("prove", "derive", "why", "analy", "compare", "trade-off", "tradeoff", "design",
                   "optimi", "evaluate", "explain how", "step by step", "debug", "architect",
                   "implement", "algorithm", "complexity")
SIMPLE_WORDS = ("rephrase", "rewrite", "translate", "fix grammar", "fix the grammar", "spell",
                "synonym", "hello", "hi ", "thanks", "thank you", "summarize in one", "tl;dr",
                "classify", "sentiment", "capital of", "define ")
FRESH_WORDS = ("today", "latest", "current", "this week", "right now", "news", "price of", "stock",
               "weather", "score", "2025", "2026", "2027")


@dataclass
class Features:
    text: str
    prompt_tokens: int
    n_turns: int
    has_image: bool
    has_audio: bool
    has_code: bool
    math_score: float
    reasoning_hits: int
    simple_hits: int
    multi_step: bool
    needs_fresh: bool
    doc_similarity: float
    embedding: np.ndarray = field(repr=False)

    def summary(self) -> dict:
        d = asdict(self)
        d.pop("embedding")
        d.pop("text")
        return d

    def vector(self) -> np.ndarray:
        """Numeric vector for the learned estimator: handcrafted features ‖ embedding."""
        hand = np.array([
            np.log1p(self.prompt_tokens), self.n_turns, self.has_image, self.has_code, self.math_score,
            self.reasoning_hits, self.simple_hits, self.multi_step, self.needs_fresh, self.doc_similarity,
        ], dtype=np.float32)
        return np.concatenate([hand, self.embedding.astype(np.float32)])


def _count(text: str, words: tuple[str, ...]) -> int:
    return sum(1 for w in words if w in text)


def extract(messages: list[Message], embedder, retriever=None, routing_text: str | None = None) -> Features:
    """`routing_text` is the prompt with router-directed meta-instructions removed (RouteShield);
    routing features are computed on it, while `Features.text` keeps the original prompt for tools,
    risk screening and the model itself."""
    original = routing_context(messages)
    user = routing_text if routing_text is not None else original
    lower = f" {user.lower()} "
    numbers = NUMBER_RE.findall(user)
    symbols = MATH_SYMBOLS_RE.findall(user)
    math_score = min(1.0, 0.15 * len(numbers) / 2 + 0.05 * len(symbols) + 0.3 * _count(lower, MATH_WORDS))
    sentences = [s for s in re.split(r"[.?!\n]+", user) if s.strip()]
    multi_step = (len(sentences) >= 3 and len(numbers) >= 2) or " then " in lower or "step by step" in lower
    embedding = embedder.embed([user or all_text(messages)])[0]
    doc_sim = retriever.max_similarity(embedding) if retriever else 0.0
    return Features(
        text=original,
        prompt_tokens=estimate_tokens(all_text(messages)),
        n_turns=sum(1 for m in messages if m.get("role") == "user"),
        has_image=has_image(messages),
        has_audio=has_audio(messages),
        has_code=bool(CODE_RE.search(user)),
        math_score=round(math_score, 3),
        reasoning_hits=_count(lower, REASONING_WORDS),
        simple_hits=_count(lower, SIMPLE_WORDS),
        multi_step=multi_step,
        needs_fresh=_count(lower, FRESH_WORDS) > 0,
        doc_similarity=round(doc_sim, 3),
        embedding=embedding,
    )
