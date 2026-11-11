"""Experience memory: a training-free, self-updating complexity estimator.

Every request whose outcome is known becomes a labelled point: (embedding, tier → correct?).
Outcomes come from the benchmark's labelling runs (seed data), from the cross-family verifier on
live traffic, and from explicit user feedback. To estimate a new request, the k most similar
past requests vote on P(correct | tier). The vote is smoothed toward the heuristic prior when
there is little similar evidence, so the estimator starts out as the heuristic and becomes
data-driven as traffic accumulates. No training run, no retraining.

Why kNN instead of a trained classifier: LLMRouterBench (2026) found that lightweight
training-free routers (e.g. Avengers' clustering) match heavier learned routers. A memory can also
be updated online and explained ("7 similar requests: T0 solved 2/7").
"""

import json
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.providers.registry import LADDER

log = logging.getLogger(__name__)


@dataclass
class MemoryEstimate:
    p_correct: dict[str, float]
    support: float  # total similarity weight of the neighbours used
    neighbours: int
    top_similarity: float
    evidence: dict[str, tuple[float, float]]  # tier -> (weighted successes, weighted trials)

    def describe(self) -> str:
        parts = []
        for t in LADDER:
            s, n = self.evidence.get(t, (0.0, 0.0))
            if n > 0:
                parts.append(f"{t} {s:.1f}/{n:.1f}")
        return (f"memory: {self.neighbours} similar past requests (top sim {self.top_similarity:.2f}); "
                f"weighted solve-rate " + ", ".join(parts))


class ExperienceMemory:
    def __init__(self, dim: int, embedder_name: str, path: Path | None = None, k: int = 16,
                 min_similarity: float = 0.55, sharpness: float = 6.0, prior_strength: float = 1.5,
                 max_items: int = 20_000):
        self.dim = dim
        self.embedder_name = embedder_name
        self.path = path
        self.k = k
        self.min_similarity = min_similarity
        self.sharpness = sharpness
        self.prior_strength = prior_strength
        self.max_items = max_items
        self._vecs = np.zeros((0, dim), dtype=np.float32)
        self._labels = np.zeros((0, len(LADDER)), dtype=np.float32)  # NaN = tier not observed
        self._meta: list[dict] = []
        self._pending = 0
        self._lock = threading.Lock()
        # Called after every add(key, vec, outcomes, source); used to persist online learning to the DB.
        self.on_add = None

    def __len__(self) -> int:
        return len(self._meta)

    # ---- writes ---------------------------------------------------------------------------

    def add(self, vec: np.ndarray, outcomes: dict[str, float], source: str, key: str | None = None,
            **meta) -> None:
        """Record outcomes for one request. `outcomes` maps tier → 1.0 (correct) / 0.0 (wrong).
        If `key` matches an existing item, its outcomes are merged instead of adding a duplicate."""
        row = np.full(len(LADDER), np.nan, dtype=np.float32)
        for tier, y in outcomes.items():
            if tier in LADDER and y is not None:
                row[LADDER.index(tier)] = float(y)
        if np.all(np.isnan(row)):
            return
        vec = np.asarray(vec, dtype=np.float32).reshape(-1)
        if vec.shape[0] != self.dim:
            return
        if self.on_add is not None:
            try:
                self.on_add(key, vec, {t: y for t, y in outcomes.items() if t in LADDER and y is not None}, source)
            except Exception:
                log.exception("experience persistence hook failed")
        with self._lock:
            if key is not None:
                for i, m in enumerate(self._meta):
                    if m.get("key") == key:
                        known = ~np.isnan(row)
                        self._labels[i, known] = row[known]
                        m["updated"] = time.time()
                        self._pending += 1
                        return
            self._vecs = np.vstack([self._vecs, vec[None, :]])
            self._labels = np.vstack([self._labels, row[None, :]])
            self._meta.append({"source": source, "key": key, "ts": time.time(), **meta})
            if len(self._meta) > self.max_items:  # forget the oldest experience first
                self._vecs, self._labels, self._meta = self._vecs[1:], self._labels[1:], self._meta[1:]
            self._pending += 1

    # ---- reads ----------------------------------------------------------------------------

    def estimate(self, vec: np.ndarray, prior: dict[str, float], exclude_keys: set[str] | None = None
                 ) -> MemoryEstimate | None:
        if not self._meta:
            return None
        with self._lock:
            vecs, labels, meta = self._vecs, self._labels, self._meta
        sims = vecs @ np.asarray(vec, dtype=np.float32).reshape(-1)
        if exclude_keys:
            for i, m in enumerate(meta):
                if m.get("key") in exclude_keys:
                    sims[i] = -1.0
        order = np.argsort(-sims)[: self.k]
        order = [i for i in order if sims[i] >= self.min_similarity]
        if not order:
            return None
        # Weight neighbours by how similar they are, relative to the similarity floor.
        w = np.array([((sims[i] - self.min_similarity) / (1 - self.min_similarity)) ** 2 for i in order])
        w = np.exp(self.sharpness * w) - 1.0
        p, evidence = {}, {}
        for j, tier in enumerate(LADDER):
            ys = labels[order, j]
            seen = ~np.isnan(ys)
            succ = float(np.sum(w[seen] * ys[seen]))
            trials = float(np.sum(w[seen]))
            evidence[tier] = (succ, trials)
            prior_t = prior.get(tier, 0.5)
            p[tier] = (succ + self.prior_strength * prior_t) / (trials + self.prior_strength)
        # A bigger tier is at least as capable in expectation; enforce monotonicity up the ladder.
        running = 0.0
        for tier in LADDER:
            running = max(running, p[tier])
            p[tier] = round(running, 3)
        return MemoryEstimate(p_correct=p, support=float(np.sum(w)), neighbours=len(order),
                              top_similarity=float(sims[order[0]]), evidence=evidence)

    def stats(self) -> dict:
        with self._lock:
            labels = self._labels
            sources: dict[str, int] = {}
            for m in self._meta:
                sources[m["source"]] = sources.get(m["source"], 0) + 1
        solve = {}
        for j, tier in enumerate(LADDER):
            col = labels[:, j] if len(labels) else np.array([])
            seen = col[~np.isnan(col)] if len(col) else col
            rate = round(float(seen.mean()), 3) if len(seen) else None
            solve[tier] = {"observed": int(len(seen)), "solve_rate": rate}
        return {"items": len(self._meta), "embedder": self.embedder_name, "sources": sources, "per_tier": solve}

    # ---- persistence ----------------------------------------------------------------------

    def save(self, force: bool = False) -> None:
        if not self.path or (not force and self._pending == 0):
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            tmp = self.path.with_suffix(".tmp.npz")
            np.savez_compressed(tmp, vecs=self._vecs, labels=self._labels)
            tmp.replace(self.path)
            self.path.with_suffix(".json").write_text(json.dumps(
                {"embedder": self.embedder_name, "dim": self.dim, "ladder": LADDER, "meta": self._meta}))
            self._pending = 0

    def maybe_save(self, every: int = 25) -> None:
        if self._pending >= every:
            try:
                self.save()
            except Exception:
                log.exception("could not persist experience memory")

    @classmethod
    def load(cls, path: Path, dim: int, embedder_name: str, **kw) -> "ExperienceMemory":
        mem = cls(dim, embedder_name, path=path, **kw)
        meta_path = path.with_suffix(".json")
        if not path.exists() or not meta_path.exists():
            return mem
        try:
            info = json.loads(meta_path.read_text())
            if info.get("embedder") != embedder_name or info.get("dim") != dim or info.get("ladder") != LADDER:
                log.warning("experience memory at %s was built with %s (dim %s); current embedder is %s — "
                            "starting empty", path, info.get("embedder"), info.get("dim"), embedder_name)
                return mem
            data = np.load(path)
            mem._vecs, mem._labels, mem._meta = data["vecs"], data["labels"], info["meta"]
            log.info("loaded experience memory: %d items", len(mem))
        except Exception as e:
            log.warning("could not load experience memory (%s); starting empty", e)
        return mem
