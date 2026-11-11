"""In-memory vector index over the company docs in data/docs (rebuilt at startup)."""

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Chunk:
    source: str
    heading: str
    text: str


@dataclass
class Hit:
    score: float
    chunk: Chunk


class Retriever:
    def __init__(self, embedder, max_chars: int = 900):
        self.embedder = embedder
        self.max_chars = max_chars
        self.chunks: list[Chunk] = []
        self._matrix = np.zeros((0, embedder.dim), dtype=np.float32)

    def index_dir(self, docs_dir: Path) -> int:
        chunks = []
        for path in sorted(docs_dir.glob("**/*.md")):
            chunks.extend(self._chunk(path.name, path.read_text()))
        self.add(chunks)
        return len(chunks)

    def add(self, chunks: list[Chunk]) -> None:
        if not chunks:
            return
        vecs = self.embedder.embed([f"{c.heading}\n{c.text}" for c in chunks], kind="document")
        self.chunks.extend(chunks)
        self._matrix = np.vstack([self._matrix, vecs])

    def _chunk(self, source: str, text: str) -> list[Chunk]:
        out, heading = [], source
        for block in re.split(r"\n(?=#{1,3} )", text):
            lines = block.strip().splitlines()
            if not lines:
                continue
            if lines[0].startswith("#"):
                heading = lines[0].lstrip("# ").strip()
                body = "\n".join(lines[1:]).strip()
            else:
                body = block.strip()
            for i in range(0, len(body), self.max_chars):
                piece = body[i:i + self.max_chars].strip()
                if piece:
                    out.append(Chunk(source=source, heading=heading, text=piece))
        return out

    def search_vec(self, vec: np.ndarray, k: int = 4) -> list[Hit]:
        if not self.chunks:
            return []
        scores = self._matrix @ vec
        top = np.argsort(-scores)[:k]
        return [Hit(score=float(scores[i]), chunk=self.chunks[i]) for i in top]

    def search(self, query: str, k: int = 4) -> list[Hit]:
        return self.search_vec(self.embedder.embed([query])[0], k)

    def max_similarity(self, vec: np.ndarray) -> float:
        hits = self.search_vec(vec, k=1)
        return hits[0].score if hits else 0.0
