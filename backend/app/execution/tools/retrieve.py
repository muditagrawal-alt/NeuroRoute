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
            if path.name.startswith("."):
                continue
            chunks.extend(self._chunk(path.name, path.read_text(encoding="utf-8", errors="replace")))
        self.add(chunks)
        return len(chunks)

    def add(self, chunks: list[Chunk]) -> None:
        if not chunks:
            return
        vecs = self.embedder.embed([f"{c.heading}\n{c.text}" for c in chunks], kind="document")
        self.chunks.extend(chunks)
        self._matrix = np.vstack([self._matrix, vecs])

    def replace(self, source: str, text: str | None) -> int:
        """Swap one document's chunks (None removes it). The new index is built aside and assigned in one
        step, so searches running in other threads never see a half-updated index."""
        keep = [i for i, c in enumerate(self.chunks) if c.source != source]
        new = self._chunk(source, text) if text else []
        vecs = (self.embedder.embed([f"{c.heading}\n{c.text}" for c in new], kind="document") if new
                else np.zeros((0, self._matrix.shape[1]), dtype=np.float32))
        chunks, matrix = [self.chunks[i] for i in keep] + new, np.vstack([self._matrix[keep], vecs])
        self.chunks, self._matrix = chunks, matrix
        return len(new)

    def sources(self) -> list[dict]:
        out: dict[str, dict] = {}
        for c in self.chunks:
            row = out.setdefault(c.source, {"source": c.source, "chunks": 0, "chars": 0, "sections": []})
            row["chunks"] += 1
            row["chars"] += len(c.text)
            if c.heading not in row["sections"]:
                row["sections"].append(c.heading)
        return sorted(out.values(), key=lambda r: r["source"])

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
