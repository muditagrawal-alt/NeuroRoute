"""Verified-answer cache.

Production semantic caches are known to return confident wrong answers: "refund for $50" matches
"refund for $500" at cosine 0.97. This cache is conservative by design:

* it stores **only** answers that terminated `confident` with confidence ≥ `min_confidence`,
  low risk, no images, no web search (fresh information goes stale) and no forced tier;
* an exact hit requires the same preset and the same full conversation (hash);
* a semantic hit additionally requires a single-turn request, cosine ≥ `threshold`, and the
  **same numbers and capitalised entities** in both prompts;
* entries expire after `ttl_s` and the cache is a bounded LRU.
"""

import hashlib
import json
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np

_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_CAPS = re.compile(r"\b[A-Z][a-zA-Z0-9]+")


def _numbers(text: str) -> frozenset[str]:
    return frozenset(n.replace(",", "") for n in _NUM.findall(text))


def _entities(text: str) -> frozenset[str]:
    """Capitalised words that are not sentence-initial (names, products, places)."""
    out = set()
    for m in _CAPS.finditer(text):
        before = text[:m.start()].rstrip()
        if before and before[-1] not in ".!?:\n\"'(":
            out.add(m.group(0).lower())
    return frozenset(out)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def conversation_key(messages: list[dict], preset: str) -> str:
    payload = json.dumps([[m.get("role"), m.get("content")] for m in messages], sort_keys=True, default=str)
    return hashlib.sha256(f"{preset}|{_norm(payload)}".encode()).hexdigest()


@dataclass
class CacheEntry:
    key: str
    preset: str
    text: str
    vec: np.ndarray
    answer: str
    summary: dict
    created: float = field(default_factory=time.time)
    hits: int = 0


@dataclass
class CacheHit:
    entry: CacheEntry
    kind: str  # exact | semantic
    similarity: float


class AnswerCache:
    def __init__(self, threshold: float = 0.95, ttl_s: float = 86_400, max_entries: int = 5_000,
                 min_confidence: float = 0.85):
        self.threshold = threshold
        self.ttl_s = ttl_s
        self.max_entries = max_entries
        self.min_confidence = min_confidence
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()
        self.stats = {"lookups": 0, "exact_hits": 0, "semantic_hits": 0, "guard_rejections": 0, "stores": 0}

    def __len__(self) -> int:
        return len(self._entries)

    def _expired(self, e: CacheEntry, now: float) -> bool:
        return now - e.created > self.ttl_s

    def lookup(self, messages: list[dict], text: str, vec: np.ndarray, preset: str) -> CacheHit | None:
        now = time.time()
        self.stats["lookups"] += 1
        key = conversation_key(messages, preset)
        with self._lock:
            e = self._entries.get(key)
            if e and not self._expired(e, now):
                e.hits += 1
                self._entries.move_to_end(key)
                self.stats["exact_hits"] += 1
                return CacheHit(e, "exact", 1.0)
            if sum(1 for m in messages if m.get("role") == "user") != 1:
                return None
            best, best_sim = None, 0.0
            for cand in self._entries.values():
                if cand.preset != preset or self._expired(cand, now):
                    continue
                sim = float(cand.vec @ vec)
                if sim > best_sim:
                    best, best_sim = cand, sim
            if best is None or best_sim < self.threshold:
                return None
            if _numbers(best.text) != _numbers(text) or _entities(best.text) != _entities(text):
                self.stats["guard_rejections"] += 1
                return None
            best.hits += 1
            self._entries.move_to_end(best.key)
            self.stats["semantic_hits"] += 1
            return CacheHit(best, "semantic", best_sim)

    def eligible(self, trace, has_image: bool, used_web: bool, forced: bool) -> bool:
        return (trace.terminated == "confident" and trace.confidence >= self.min_confidence
                and trace.risk_level == "low" and not has_image and not used_web and not forced)

    def store(self, messages: list[dict], text: str, vec: np.ndarray, preset: str, answer: str,
              summary: dict) -> None:
        key = conversation_key(messages, preset)
        with self._lock:
            self._entries[key] = CacheEntry(key, preset, text, np.asarray(vec, dtype=np.float32), answer, summary)
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)
            self.stats["stores"] += 1

    def snapshot(self) -> dict:
        return {"entries": len(self._entries), **self.stats}
