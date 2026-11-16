import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.schemas import CreateKeyRequest, FeedbackRequest
from app.core.auth import DEMO_KEY_ID, AdminDep, ApiKeyDep, hash_key, new_key, trace_scope
from app.core.config import REPO_DIR
from app.db import repo
from app.db.models import ApiKey

router = APIRouter()


@router.get("/healthz")
async def healthz(request: Request):
    s = request.app.state.services
    return {"status": "ok", "models_file": s.settings.nr_models_file, "profile": s.settings.profile,
            "providers_enabled": sorted(s.registry.enabled),
            "tiers_available": [t for t in s.registry.tiers if s.registry.has_tier(t)],
            "tiers": {t: [m.key for m in s.registry.candidates(t)] for t in s.registry.tiers},
            "doc_chunks": len(s.retriever.chunks), "estimator": s.orchestrator.estimator.source,
            "embedder": s.orchestrator.embedder.name,
            "memory_items": len(s.memory) if s.memory is not None else None,
            "calibrated_confidence": s.orchestrator.confidence_model is not None}


@router.get("/v1/public/config")
async def public_config(request: Request):
    """Unauthenticated: what the dashboard needs before the user has entered a key."""
    s = request.app.state.services
    return {"demo_key": s.settings.public_demo_key or None, "production": s.settings.production,
            "profile": s.settings.profile,
            "demo_limits": s.demo_limiter.snapshot() if s.demo_limiter else None}


@router.get("/v1/memory/stats")
async def memory_stats(request: Request, _: int | None = ApiKeyDep):
    s = request.app.state.services
    return {"memory": s.memory.stats() if s.memory is not None else None,
            "cache": s.cache.snapshot() if s.cache is not None else None}


@router.get("/v1/bench/latest")
async def bench_latest(request: Request, profile: str | None = None, _: int | None = ApiKeyDep):
    """Benchmark report for `profile` (default: the running profile, else the local-ladder run)."""
    results = REPO_DIR / "bench" / "results"
    available = sorted(p.stem.removeprefix("latest-") for p in results.glob("latest-*.json") if "smoke" not in p.stem)
    active = request.app.state.services.settings.profile
    for name in ([profile] if profile else [active, "local", *available]):
        if name in available:
            data = json.loads((results / f"latest-{name}.json").read_text())
            data.setdefault("meta", {}).update(report_profile=name, available_profiles=available)
            return data
    raise HTTPException(404, "no benchmark results yet — run bench/run_bench.py")


@router.get("/v1/traces")
async def traces(request: Request, limit: int = 50, offset: int = 0, tier: str | None = None,
                 terminated: str | None = None, risk: str | None = None, q: str | None = None,
                 user_id: int | None = None, _: int | None = ApiKeyDep):
    scope = await trace_scope(request)
    if user_id is not None and scope is None:  # admins can narrow the list to one account
        scope = await repo.key_ids_of(request.app.state.services.sessionmaker, user_id)
    rows, total = await repo.list_traces(
        request.app.state.services.sessionmaker, max(1, min(limit, 200)), max(0, offset),
        scope, tier, terminated, risk, (q or "").strip()[:100] or None)
    return {"data": rows, "total": total}


@router.get("/v1/traces/{trace_id}")
async def trace_detail(trace_id: str, request: Request, _: int | None = ApiKeyDep):
    row = await repo.get_trace(request.app.state.services.sessionmaker, trace_id, await trace_scope(request))
    if row is None:
        raise HTTPException(404, "trace not found")
    return row


@router.get("/v1/stats/summary")
async def stats_summary(request: Request, window: str = "24h", _: int | None = ApiKeyDep):
    return await repo.summary(request.app.state.services.sessionmaker, window, await trace_scope(request))


@router.get("/v1/stats/timeseries")
async def stats_timeseries(request: Request, window: str = "24h", _: int | None = ApiKeyDep):
    return await repo.timeseries(request.app.state.services.sessionmaker, window, await trace_scope(request))


@router.get("/v1/stats/stream")
async def stats_stream(request: Request, _: int | None = ApiKeyDep):
    bus = request.app.state.services.events
    scope = await trace_scope(request)  # callers only receive events for requests they own
    queue = bus.subscribe()

    async def gen():
        try:
            yield ": connected\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    if scope is None or event.get("owner") in scope:
                        yield f"data: {json.dumps(event)}\n\n"
                except TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(queue)

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/v1/feedback")
async def feedback(body: FeedbackRequest, request: Request, api_key_id: int | None = ApiKeyDep):
    services = request.app.state.services
    scope = await trace_scope(request)
    ok = await repo.set_feedback(services.sessionmaker, body.trace_id, body.rating, body.correct, scope)
    # Traces are stored by a background task after the response is sent, so feedback sent straight away can
    # arrive first. If this process just served the trace, give the write a moment.
    for _ in range(20):
        if ok or body.trace_id not in services.orchestrator._recent:
            break
        await asyncio.sleep(0.05)
        ok = await repo.set_feedback(services.sessionmaker, body.trace_id, body.rating, body.correct, scope)
    if not ok:
        raise HTTPException(404, "trace not found")
    # Anonymous public-demo feedback is recorded but never trains the shared router: otherwise anyone could
    # flood "wrong" ratings to push traffic onto expensive tiers (a cost-escalation attack).
    learned = api_key_id != DEMO_KEY_ID and services.orchestrator.feedback(body.trace_id, body.correct)
    return {"ok": True, "memory_updated": learned}


@router.get("/v1/providers/health")
async def providers_health(request: Request, _: int | None = ApiKeyDep):
    s = request.app.state.services
    tiers = {t: [{"model": m.key, "available": s.quota.available(m), "rpm": m.rpm, "rpd": m.rpd}
                 for m in s.registry.candidates(t)] for t in s.registry.tiers}
    return {"enabled": sorted(s.registry.enabled), "tiers": tiers, "usage": s.quota.snapshot()}


@router.post("/admin/keys", dependencies=[AdminDep])
async def create_key(body: CreateKeyRequest, request: Request):
    key = new_key()
    async with request.app.state.services.sessionmaker() as s:
        row = ApiKey(name=body.name, key_hash=hash_key(key), prefix=key[:12])
        s.add(row)
        await s.commit()
        await s.refresh(row)
    return {"id": row.id, "name": row.name, "key": key, "note": "store this key now; it is not shown again"}
