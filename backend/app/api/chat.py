import asyncio
import json
import logging
import time

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.schemas import ChatRequest
from app.core.auth import ApiKeyDep
from app.core.messages import estimate_tokens
from app.db import repo
from app.providers.pool import AllProvidersFailed
from app.routing.policy import PRESETS, RouteOptions

log = logging.getLogger(__name__)
router = APIRouter()


@router.get("/v1/models")
async def list_models(request: Request):
    registry = request.app.state.services.registry
    presets = [f"neuroroute/{p}" for p in PRESETS]
    tiers = [f"neuroroute/tier/{t}" for t in registry.tiers if registry.has_tier(t)]
    return {"object": "list", "data": [{"id": m, "object": "model", "owned_by": "neuroroute"}
                                       for m in presets + tiers]}


@router.post("/v1/route/plan")
async def route_plan(body: ChatRequest, request: Request, _: int | None = ApiKeyDep):
    """Dry run: the pathway the router would choose for this request. No model is called."""
    opts, model = body.neuroroute or RouteOptions(), body.model
    if model.startswith("neuroroute/tier/"):
        opts.force_tier = model.rsplit("/", 1)[-1]
        model = "neuroroute/auto"
    try:
        return await request.app.state.services.orchestrator.preview(body.messages, model, opts, body.passthrough())
    except AllProvidersFailed as e:  # no tier is configured at all (no provider keys)
        raise HTTPException(503, {"message": "no model provider is configured for this tier", "tier": e.tier,
                                  "attempts": e.attempts}) from e


@router.post("/v1/chat/completions")
async def chat_completions(body: ChatRequest, request: Request, background: BackgroundTasks,
                           api_key_id: int | None = ApiKeyDep):
    services = request.app.state.services
    opts = body.neuroroute or RouteOptions()
    model = body.model
    if getattr(request.state, "demo", False):
        _apply_demo_limits(request, services, body)
    principal = getattr(request.state, "principal", None)
    if principal is not None and principal.user is not None and not principal.is_admin:
        wait = services.user_limiter.check(f"user:{principal.user.id}")
        if wait is not None:
            raise HTTPException(429, "account rate limit reached; try again shortly",
                                headers={"Retry-After": str(int(wait) + 1)})
    if model.startswith("neuroroute/tier/"):
        opts.force_tier = model.rsplit("/", 1)[-1]
        model = "neuroroute/auto"
    try:
        result = await services.orchestrator.run(
            body.messages, model=model, opts=opts, temperature=body.temperature,
            max_tokens=body.max_tokens or body.max_completion_tokens, passthrough=body.passthrough(),
            owner=api_key_id)
    except AllProvidersFailed as e:
        raise HTTPException(503, {"message": "all providers for this tier are unavailable or rate-limited",
                                  "tier": e.tier, "attempts": e.attempts}) from e

    trace = result.trace
    background.add_task(_persist, services, trace, api_key_id)

    created = int(time.time())
    completion_id = "chatcmpl-" + trace.id
    # Usage of the call that produced the returned answer; every internal call (verifier, escalations)
    # is itemised in the `neuroroute` trace block.
    answering = [s for s in trace.steps if s.kind in ("generate", "self_consistency", "repair") and s.status == "ok"]
    last = answering[-1] if answering else None
    usage = {"prompt_tokens": (last.tokens_in if last and last.tokens_in else trace.features.get("prompt_tokens", 0)),
             "completion_tokens": (last.tokens_out if last and last.tokens_out else estimate_tokens(result.answer))}
    usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
    headers = {"x-neuroroute-trace-id": trace.id}
    extra = {"neuroroute": trace.summary()} if opts.return_trace else {}

    if body.stream:
        return StreamingResponse(_stream(completion_id, created, body.model, result, extra),
                                 media_type="text/event-stream", headers=headers)
    message = {"role": "assistant", "content": result.answer or (None if result.tool_calls else "")}
    if result.tool_calls:
        message["tool_calls"] = result.tool_calls
    return JSONResponse({
        "id": completion_id, "object": "chat.completion", "created": created, "model": body.model,
        "choices": [{"index": 0, "message": message, "finish_reason": result.finish_reason}],
        "usage": usage, **extra,
    }, headers=headers)


def _apply_demo_limits(request: Request, services, body: ChatRequest) -> None:
    """Public demo key: per-IP and daily request caps, bounded output, no forced reasoning tier."""
    limiter = services.demo_limiter
    ip = request.client.host if request.client else "unknown"
    wait = limiter.check(ip) if limiter else None
    if wait is not None:
        raise HTTPException(429, "demo rate limit reached; try again shortly or self-host NeuroRoute",
                            headers={"Retry-After": str(int(wait) + 1)})
    cap = services.settings.demo_max_tokens
    body.max_tokens = min(body.max_tokens or cap, cap)
    body.max_completion_tokens = None
    if body.model.startswith("neuroroute/tier/"):
        raise HTTPException(403, "forced tiers are not available with the public demo key")


async def _persist(services, trace, api_key_id):
    try:
        await repo.save_trace(services.sessionmaker, trace, api_key_id)
    except Exception:
        log.exception("failed to persist trace %s", trace.id)
    services.events.publish({"type": "trace", "trace": trace.summary(), "owner": api_key_id,
                             "prompt_preview": trace.prompt_preview})


async def _stream(cid: str, created: int, model: str, result, extra: dict):
    """The plan runs to completion (it may verify/escalate) before streaming the final answer, so the
    client only ever receives an answer that passed the confidence check."""
    answer = result.answer
    def chunk(delta: dict, finish: str | None = None, **more) -> str:
        return "data: " + json.dumps({"id": cid, "object": "chat.completion.chunk", "created": created,
                                      "model": model, "choices": [{"index": 0, "delta": delta,
                                                                   "finish_reason": finish}], **more}) + "\n\n"

    yield chunk({"role": "assistant"})
    for i in range(0, len(answer), 48):
        yield chunk({"content": answer[i:i + 48]})
        await asyncio.sleep(0)
    if result.tool_calls:
        yield chunk({"tool_calls": [{"index": i, **tc} for i, tc in enumerate(result.tool_calls)]})
    yield chunk({}, result.finish_reason, **extra)
    yield "data: [DONE]\n\n"
