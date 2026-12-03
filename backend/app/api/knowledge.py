"""The documents the gateway retrieves from when a request needs company context.

Everyone signed in can list them and test a search; adding and removing documents is for admins, because
the knowledge base is shared by every account on the deployment. Documents are Markdown files in the docs
directory, so they survive a restart wherever that directory is persistent.
"""

import asyncio
import re

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.auth import AdminUserDep, NonDemoDep
from app.db.catalyst import CatalystStore
from app.db.models import User

router = APIRouter(prefix="/v1/knowledge")
MAX_DOCS = 200


class Document(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=200_000)


class Query(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(4, ge=1, le=10)


def _filename(name: str) -> str:
    stem = re.sub(r"[^a-z0-9]+", "-", name.lower().removesuffix(".md")).strip("-")
    if not stem:
        raise HTTPException(422, "use letters or numbers in the document name")
    return stem + ".md"


@router.get("")
async def documents(request: Request, _: int | None = NonDemoDep):
    s = request.app.state.services
    rows = s.retriever.sources()
    return {"data": rows, "chunks": sum(r["chunks"] for r in rows), "embedder": s.retriever.embedder.name,
            "relevance_threshold": s.retriever.embedder.relevance_threshold}


@router.post("/search")
async def search(body: Query, request: Request, _: int | None = NonDemoDep):
    """What retrieval would hand the model for this question, with similarity scores."""
    s = request.app.state.services
    hits = await asyncio.to_thread(s.retriever.search, body.query, body.k)
    threshold = s.retriever.embedder.relevance_threshold
    return {"threshold": threshold, "would_retrieve": bool(hits) and hits[0].score >= threshold,
            "hits": [{"score": round(h.score, 4), "source": h.chunk.source, "heading": h.chunk.heading,
                      "text": h.chunk.text} for h in hits]}


@router.post("", status_code=201)
async def add_document(body: Document, request: Request, me: User = AdminUserDep):
    s = request.app.state.services
    source = _filename(body.name)
    existing = {r["source"] for r in s.retriever.sources()}
    if source not in existing and len(existing) >= MAX_DOCS:
        raise HTTPException(409, f"limit of {MAX_DOCS} documents reached; remove one first")
    if isinstance(s.storage, CatalystStore):
        await s.storage.save_knowledge_document(source, body.text)
    else:
        s.settings.docs_dir.mkdir(parents=True, exist_ok=True)
        (s.settings.docs_dir / source).write_text(body.text)
    chunks = await asyncio.to_thread(s.retriever.replace, source, body.text)
    return {"source": source, "chunks": chunks, "replaced": source in existing}


@router.delete("/{source}")
async def remove_document(source: str, request: Request, me: User = AdminUserDep):
    s = request.app.state.services
    if source not in {r["source"] for r in s.retriever.sources()}:
        raise HTTPException(404, "document not found")
    if isinstance(s.storage, CatalystStore):
        await s.storage.delete_knowledge_document(_filename(source))
    else:
        path = s.settings.docs_dir / _filename(source)
        if path.is_file():
            path.unlink()
    await asyncio.to_thread(s.retriever.replace, source, None)
    return {"ok": True}
