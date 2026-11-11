"""Text embeddings, all local:
1. Ollama `nomic-embed-text` (if the Ollama server is running and the model is pulled),
2. fastembed bge-small (local ONNX, if installed),
3. a hashing embedder (no downloads — tests and offline dev always work).

`embed(texts, kind)` takes kind="query" for requests and "document" for indexed chunks;
asymmetric models (nomic) use different prefixes for the two.
"""

import hashlib
import logging
import re

import numpy as np

log = logging.getLogger(__name__)
_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an the and or but if of to in on at by for with from as is are was were be been being it its this "
    "that these those i you he she we they me my your our their what which who whom how why when where "
    "do does did can could should would will shall may might must not no so than then there here about "
    "into over under up down out please thanks thank help".split()
)


class HashingEmbedder:
    name = "hashing"
    dim = 384
    # Cosine above which a doc chunk is considered relevant to the query.
    relevance_threshold = 0.2

    def embed(self, texts: list[str], kind: str = "query") -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            words = [w for w in _WORD.findall(text.lower()) if w not in _STOP]
            grams = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
            for g in grams:
                h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "little")
                out[i, h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


class FastEmbedEmbedder:
    name = "fastembed/bge-small-en-v1.5"
    dim = 384
    relevance_threshold = 0.69  # bge-small: private-docs questions ≥ 0.70, others ≤ 0.69 on the benchmark

    def __init__(self):
        from fastembed import TextEmbedding

        self._model = TextEmbedding("BAAI/bge-small-en-v1.5")

    def embed(self, texts: list[str], kind: str = "query") -> np.ndarray:
        return np.asarray(list(self._model.embed(texts)), dtype=np.float32)


class OllamaEmbedder:
    """nomic-embed-text served by a local Ollama (768-d, ~10 ms per query once loaded)."""

    dim = 768
    relevance_threshold = 0.62
    _PREFIX = {"query": "search_query: ", "document": "search_document: "}

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "nomic-embed-text"):
        import httpx

        self.name = f"ollama/{model}"
        self._model = model
        self._client = httpx.Client(base_url=base_url, timeout=30)
        self.embed(["warm-up"])  # fails fast if the server or model is missing

    def embed(self, texts: list[str], kind: str = "query") -> np.ndarray:
        prefix = self._PREFIX.get(kind, "")
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            r = self._client.post("/api/embed", json={
                "model": self._model, "input": [prefix + (t or " ")[:8000] for t in texts[i:i + 64]],
                "keep_alive": "60m"})
            r.raise_for_status()
            out.extend(r.json()["embeddings"])
        vecs = np.asarray(out, dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        return vecs / np.where(norms == 0, 1, norms)


def build_embedder(mode: str = "auto", ollama_url: str = "http://localhost:11434"):
    """mode: auto | ollama | fastembed | hashing."""
    if mode in ("auto", "ollama"):
        try:
            return OllamaEmbedder(ollama_url)
        except Exception as e:
            if mode == "ollama":
                raise
            log.info("ollama embeddings unavailable (%s)", e.__class__.__name__)
    if mode in ("auto", "fastembed"):
        try:
            return FastEmbedEmbedder()
        except Exception as e:  # not installed or model download blocked
            if mode == "fastembed":
                raise
            log.info("fastembed unavailable (%s)", e.__class__.__name__)
    log.warning("using hashing embedder (lower routing/RAG quality); start Ollama with nomic-embed-text "
                "or install the ml extra for better embeddings")
    return HashingEmbedder()
