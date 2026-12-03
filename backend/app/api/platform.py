import asyncio
import json

import openai
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.schemas import ByokVerifyRequest, CreateKeyRequest, FeedbackRequest, ShadowReplayRequest
from app.core.auth import (
    DEMO_KEY_ID,
    AdminDep,
    ApiKeyDep,
    NonDemoDep,
    client_ip,
    extract_byok_keys,
    hash_key,
    new_key,
    request_ips,
    trace_scope,
    validate_byok_value,
)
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
    ip = client_ip(request)
    return {"demo_key": s.settings.public_demo_key or None, "production": s.settings.production,
            "profile": s.settings.profile,
            "demo_limits": s.demo_limiter.snapshot() if s.demo_limiter else None,
            "free_calls_limit": s.settings.free_calls_limit,
            "demo_free": s.demo_limiter.free_status(ip) if s.demo_limiter else None}


@router.get("/v1/memory/stats")
async def memory_stats(request: Request, api_key_id: int | None = ApiKeyDep):
    s = request.app.state.services
    if s.memory is not None:
        await s.orchestrator._estimator_for(api_key_id)
    memory_stats = s.orchestrator.memory_stats(api_key_id)
    return {"memory": memory_stats if memory_stats is not None else
            (s.memory.stats() if s.memory is not None and api_key_id == -1 else None),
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


@router.post("/v1/shadow/replay")
async def shadow_replay(body: ShadowReplayRequest, request: Request, api_key_id: int | None = NonDemoDep):
    """Plan-only replay: compare adaptive shadow pricing with the fixed baseline without calling models."""
    services = request.app.state.services
    principal = getattr(request.state, "principal", None)
    if principal is not None and principal.user is not None and not principal.is_admin and services.user_limiter:
        if (wait := services.user_limiter.check(f"user:{principal.user.id}")) is not None:
            raise HTTPException(429, "account rate limit reached; try again shortly",
                                headers={"Retry-After": str(int(wait) + 1)})
    rows = []
    for index, item in enumerate(body.items):
        result = await services.orchestrator.preview(
            item.messages, item.model, item.neuroroute, owner=api_key_id)
        plan = result["plan"]
        tokens_in = int(result["features"].get("prompt_tokens", 0))
        tokens_out = item.expected_output_tokens
        routed_cost = services.pricing.cost(plan["tier"], tokens_in, tokens_out)
        if plan.get("verify"):
            routed_cost += services.pricing.cost("J", tokens_in + tokens_out, 300)
        if plan["tier"] == "V":
            baseline_cost = services.pricing.cost("T2", tokens_in, tokens_out)
        else:
            baseline_cost = services.pricing.baseline_cost(tokens_in, tokens_out)
        # The comparison baseline is always the configured fixed tier plus one verifier call.
        baseline_cost += services.pricing.cost("J", tokens_in + tokens_out, 300)
        rows.append({
            "id": item.id or str(index), "tier": plan["tier"], "context": plan.get("context", []),
            "verify": bool(plan.get("verify")), "confidence_threshold": plan.get("conf_threshold"),
            "estimated_output_tokens": tokens_out, "estimated_cost_usd": round(routed_cost, 8),
            "fixed_baseline_cost_usd": round(baseline_cost, 8), "rationale": plan.get("rationale", []),
        })
    routed = sum(r["estimated_cost_usd"] for r in rows)
    baseline = sum(r["fixed_baseline_cost_usd"] for r in rows)
    tier_mix: dict[str, int] = {}
    for row in rows:
        tier_mix[row["tier"]] = tier_mix.get(row["tier"], 0) + 1
    return {"mode": "plan_only", "model_calls": 0, "items": rows,
            "summary": {"count": len(rows), "tier_mix": tier_mix,
                        "estimated_cost_usd": round(routed, 8),
                        "fixed_baseline_cost_usd": round(baseline, 8),
                        "estimated_savings_pct": round(100 * (1 - routed / baseline), 2) if baseline else None},
            "estimate_note": "Shadow costs use prompt tokens and each item's expected_output_tokens; "
                             "retrieval context and actual answer lengths are not measured."}


@router.get("/v1/traces")
async def traces(request: Request, limit: int = 50, offset: int = 0, tier: str | None = None,
                 terminated: str | None = None, risk: str | None = None, q: str | None = None,
                 user_id: int | None = None, _: int | None = NonDemoDep):
    scope = await trace_scope(request)
    if user_id is not None and scope is None:  # admins can narrow the list to one account
        scope = await repo.key_ids_of(request.app.state.services.persistence, user_id)
    rows, total = await repo.list_traces(
        request.app.state.services.persistence, max(1, min(limit, 200)), max(0, offset),
        scope, tier, terminated, risk, (q or "").strip()[:100] or None)
    return {"data": rows, "total": total}


@router.get("/v1/traces/{trace_id}")
async def trace_detail(trace_id: str, request: Request, _: int | None = NonDemoDep):
    row = await repo.get_trace(request.app.state.services.persistence, trace_id, await trace_scope(request))
    if row is None:
        raise HTTPException(404, "trace not found")
    return row


@router.get("/v1/stats/summary")
async def stats_summary(request: Request, window: str = "24h", _: int | None = ApiKeyDep):
    return await repo.summary(request.app.state.services.persistence, window, await trace_scope(request))


@router.get("/v1/stats/timeseries")
async def stats_timeseries(request: Request, window: str = "24h", _: int | None = ApiKeyDep):
    return await repo.timeseries(request.app.state.services.persistence, window, await trace_scope(request))


@router.get("/v1/stats/stream")
async def stats_stream(request: Request, _: int | None = NonDemoDep):
    services = request.app.state.services
    if services.active_sse_connections >= services.max_sse_connections:
        raise HTTPException(503, "live stream connection limit reached; retry shortly",
                            headers={"Retry-After": "5"})
    bus = services.events
    scope = await trace_scope(request)  # callers only receive events for requests they own
    services.active_sse_connections += 1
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
            services.active_sse_connections = max(0, services.active_sse_connections - 1)
            bus.unsubscribe(queue)

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/v1/feedback")
async def feedback(body: FeedbackRequest, request: Request, api_key_id: int | None = ApiKeyDep):
    services = request.app.state.services
    scope = await trace_scope(request)
    ok = await repo.set_feedback(services.persistence, body.trace_id, body.rating, body.correct, scope)
    # Traces are stored by a background task after the response is sent, so feedback sent straight away can
    # arrive first. If this process just served the trace, give the write a moment.
    for _ in range(20):
        if ok or body.trace_id not in services.orchestrator._recent:
            break
        await asyncio.sleep(0.05)
        ok = await repo.set_feedback(services.persistence, body.trace_id, body.rating, body.correct, scope)
    if not ok:
        raise HTTPException(404, "trace not found")
    # Anonymous public-demo feedback is recorded but never trains the shared router: otherwise anyone could
    # flood "wrong" ratings to push traffic onto expensive tiers (a cost-escalation attack).
    learned = api_key_id != DEMO_KEY_ID and services.orchestrator.feedback(body.trace_id, body.correct)
    return {"ok": True, "memory_updated": learned}


@router.get("/v1/providers/health")
async def providers_health(request: Request, _: int | None = NonDemoDep):
    s = request.app.state.services
    tiers = {t: [{"model": m.key, "available": s.quota.available(m), "rpm": m.rpm, "rpd": m.rpd}
                 for m in s.registry.candidates(t)] for t in s.registry.tiers}
    return {"enabled": sorted(s.registry.enabled), "tiers": tiers, "usage": s.quota.snapshot()}


def _nvidia_probe_model(services) -> str:
    for tier in services.registry.tiers:
        for ref in services.registry.candidates(tier):
            if ref.provider == "nvidia":
                return ref.model
    return "nvidia/nemotron-3.5-bolt-e4b"


@router.post("/v1/byok/verify")
async def verify_byok(request: Request, body: ByokVerifyRequest | None = None, _: int | None = ApiKeyDep):
    """Validate user-supplied BYOK keys against each provider without modifying server state."""
    services = request.app.state.services
    ip, raw_peer = request_ips(request)
    if services.byok_verify_limiter:
        if (wait := services.byok_verify_limiter.check(f"verify:{ip}")) is not None:
            raise HTTPException(429, "too many key verification checks; try again in a minute",
                                headers={"Retry-After": str(int(wait) + 1)})
        if raw_peer != ip and (p_wait := services.byok_verify_limiter.check(f"verify:peer:{raw_peer}")) is not None:
            raise HTTPException(429, "too many key verification checks; try again in a minute",
                                headers={"Retry-After": str(int(p_wait) + 1)})
    keys = extract_byok_keys(request)
    if body is not None:
        for provider in ("groq", "gemini", "nvidia"):
            val = validate_byok_value(provider, getattr(body, provider) or "")
            if val:
                keys[provider] = val
    if not keys:
        raise HTTPException(400, "provide at least one provider API key (groq, gemini, or nvidia)")

    async def check_one(provider: str, api_key: str) -> tuple[str, dict]:
        cfg = services.registry.providers.get(provider)
        if cfg is None:
            return provider, {"ok": False, "error": f"unknown provider {provider!r}"}
        client = openai.AsyncOpenAI(
            base_url=cfg.base_url,
            api_key=api_key,
            default_headers=cfg.extra_headers or None,
            max_retries=0,
            timeout=min(10.0, services.settings.nr_request_timeout_s),
        )
        try:
            if provider == "nvidia":
                # NVIDIA NIM /v1/models is unauthenticated, so run a 1-token check against a NIM model.
                await client.chat.completions.create(
                    model=_nvidia_probe_model(services),
                    messages=[{"role": "user", "content": "ok"}],
                    max_tokens=1,
                )
                return provider, {"ok": True}
            models = await client.models.list()
            count = len(getattr(models, "data", []) or [])
            return provider, {"ok": True, "models": count}
        except (openai.AuthenticationError, openai.BadRequestError):
            return provider, {"ok": False, "error": "invalid API key"}
        except openai.PermissionDeniedError:
            return provider, {"ok": False, "error": "access denied (403)"}
        except openai.RateLimitError:
            return provider, {"ok": True, "note": "rate-limited (429) — key recognized"}
        except openai.APIStatusError as e:
            return provider, {"ok": False, "error": f"provider returned HTTP {e.status_code}"}
        except (openai.APITimeoutError, openai.APIConnectionError):
            return provider, {"ok": False, "error": "could not reach provider"}
        finally:
            await client.close()

    results = dict(await asyncio.gather(*(check_one(p, k) for p, k in keys.items())))
    return {"ok": all(r["ok"] for r in results.values()), "providers": results}


@router.post("/admin/keys", dependencies=[AdminDep])
async def create_key(body: CreateKeyRequest, request: Request):
    key = new_key()
    services = request.app.state.services
    if services.storage is not None:
        row = ApiKey(name=body.name, key_hash=hash_key(key), prefix=key[:12], user_id=None, revoked=False)
        await services.storage.create_api_key(row)
    else:
        async with services.sessionmaker() as s:
            row = ApiKey(name=body.name, key_hash=hash_key(key), prefix=key[:12])
            s.add(row)
            await s.commit()
            await s.refresh(row)
    return {"id": row.id, "name": row.name, "key": key, "note": "store this key now; it is not shown again"}
