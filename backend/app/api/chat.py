import asyncio
import json
import logging
import time

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.schemas import ChatRequest
from app.core.auth import ApiKeyDep, extract_byok_keys, request_ips
from app.core.messages import estimate_tokens
from app.core.security import is_trusted_proxy, redact_secrets
from app.db import repo
from app.providers.pool import AllProvidersFailed
from app.routing.policy import PRESETS, RouteOptions

log = logging.getLogger(__name__)
router = APIRouter()
GENERATION_TIERS = {"T0", "T1", "T2", "T3", "V"}


def _resolve_tier_model(model: str, opts: RouteOptions) -> str:
    if not model.startswith("neuroroute/tier/"):
        return model
    tier = model.rsplit("/", 1)[-1]
    if tier not in GENERATION_TIERS:
        raise HTTPException(400, f"{tier!r} is not an answer generation tier")
    opts.force_tier = tier
    return "neuroroute/auto"


@router.get("/v1/models")
async def list_models(request: Request):
    registry = request.app.state.services.registry
    presets = [f"neuroroute/{p}" for p in PRESETS]
    tiers = [f"neuroroute/tier/{t}" for t in ("T0", "T1", "T2", "T3", "V")
             if registry.has_tier(t)]
    return {"object": "list", "data": [{"id": m, "object": "model", "owned_by": "neuroroute"}
                                       for m in presets + tiers]}


def _byok_required_error(limit: int, used: int) -> HTTPException:
    detail = {
        "code": "byok_required",
        "message": (
            f"You have used all {limit} free hosted API calls. "
            "Bring your own API key (BYOK) for Groq, Google Gemini, or NVIDIA NIM to continue."
        ),
        "free_calls_limit": limit,
        "free_calls_used": used,
        "free_calls_remaining": 0,
    }
    headers = {
        "x-neuroroute-free-limit": str(limit),
        "x-neuroroute-free-used": str(used),
        "x-neuroroute-free-remaining": "0",
        "x-neuroroute-byok": "false",
    }
    return HTTPException(status_code=402, detail=detail, headers=headers)


def _check_untrusted_peer(request: Request, services, ip: str, raw_peer: str) -> None:
    if raw_peer != ip and not is_trusted_proxy(raw_peer, services.settings.forwarded_allow_ips):
        if services.peer_limiter and (wait := services.peer_limiter.check(f"peer:{raw_peer}")) is not None:
            raise HTTPException(429, "too many requests from this network; try again shortly",
                                headers={"Retry-After": str(int(wait) + 1)})


@router.post("/v1/route/plan")
async def route_plan(body: ChatRequest, request: Request, api_key_id: int | None = ApiKeyDep):
    """Dry run: the pathway the router would choose for this request. No model is called."""
    services = request.app.state.services
    ip, raw_peer = request_ips(request)
    is_demo = getattr(request.state, "demo", False)
    principal = getattr(request.state, "principal", None)
    if is_demo and services.demo_limiter:
        _check_untrusted_peer(request, services, ip, raw_peer)
        if (wait := services.demo_limiter.check(ip)) is not None:
            raise HTTPException(429, "demo rate limit reached; try again shortly or self-host NeuroRoute",
                                headers={"Retry-After": str(int(wait) + 1)})
    elif principal is not None and principal.user is not None and not principal.is_admin and services.user_limiter:
        if (wait := services.user_limiter.check(f"user:{principal.user.id}")) is not None:
            raise HTTPException(429, "account rate limit reached; try again shortly",
                                headers={"Retry-After": str(int(wait) + 1)})
    opts, model = body.neuroroute or RouteOptions(), body.model
    model = _resolve_tier_model(model, opts)
    byok_keys = extract_byok_keys(request)
    try:
        return await services.orchestrator.preview(
            body.messages, model, opts, body.passthrough(), owner=api_key_id,
            provider_keys=byok_keys or None)
    except AllProvidersFailed as e:  # no tier is configured at all (no provider keys)
        raise HTTPException(503, {"message": "no model provider is configured for this tier", "tier": e.tier,
                                  "attempts": e.attempts}) from e


@router.post("/v1/chat/completions")
async def chat_completions(body: ChatRequest, request: Request, background: BackgroundTasks,
                           api_key_id: int | None = ApiKeyDep):
    services = request.app.state.services
    opts = body.neuroroute or RouteOptions()
    byok_keys = extract_byok_keys(request)
    is_demo = getattr(request.state, "demo", False)
    principal = getattr(request.state, "principal", None)
    ip, raw_peer = request_ips(request)

    if not byok_keys:
        if is_demo:
            _check_untrusted_peer(request, services, ip, raw_peer)
            if services.demo_limiter:
                demo_free = services.demo_limiter.free_status(ip)
                if demo_free and demo_free["remaining"] <= 0:
                    raise _byok_required_error(demo_free["limit"], demo_free["used"])
            _apply_demo_limits(request, services, body, ip=ip)
        elif principal is not None and principal.user is not None and not principal.is_admin:
            wait = services.user_limiter.check(f"user:{principal.user.id}")
            if wait is not None:
                raise HTTPException(429, "account rate limit reached; try again shortly",
                                    headers={"Retry-After": str(int(wait) + 1)})
            if services.free_calls and services.free_calls.limit > 0:
                user_free = await services.free_calls.status(services.persistence, principal.user.id)
                if user_free and user_free["remaining"] <= 0:
                    raise _byok_required_error(user_free["limit"], user_free["used"])

    model = _resolve_tier_model(body.model, opts)
    sem = services.inference_sem
    if sem is not None:
        try:
            await asyncio.wait_for(sem.acquire(), timeout=2.0)
        except TimeoutError as e:
            raise HTTPException(503, "gateway is handling high traffic; retry shortly",
                                headers={"Retry-After": "2"}) from e

    released_early = False
    try:
        free_info: dict[str, int] | None = None
        if not byok_keys:
            if is_demo and services.demo_limiter and services.demo_limiter.free_per_ip > 0:
                allowed, used, remaining = services.demo_limiter.consume_free(ip)
                if not allowed:
                    raise _byok_required_error(services.demo_limiter.free_per_ip, used)
                free_info = {"limit": services.demo_limiter.free_per_ip, "used": used, "remaining": remaining}
            elif (not is_demo and principal is not None and principal.user is not None
                  and not principal.is_admin and services.free_calls and services.free_calls.limit > 0):
                allowed, used, remaining = await services.free_calls.consume(services.persistence, principal.user.id)
                if not allowed:
                    raise _byok_required_error(services.free_calls.limit, used)
                free_info = {"limit": services.free_calls.limit, "used": used, "remaining": remaining}

        extra_headers = {"x-neuroroute-byok": "true" if byok_keys else "false"}
        if free_info is not None:
            extra_headers.update({
                "x-neuroroute-free-limit": str(free_info["limit"]),
                "x-neuroroute-free-used": str(free_info["used"]),
                "x-neuroroute-free-remaining": str(free_info["remaining"]),
            })

        created = int(time.time())
        if body.stream:
            queue: asyncio.Queue = asyncio.Queue()
            trace_holder = {}
            trace_ready = asyncio.Event()

            async def on_chunk(delta: str) -> None:
                await queue.put(("delta", delta))

            def on_trace(trace) -> None:
                trace_holder["trace"] = trace
                trace_ready.set()

            async def execute_streamed():
                try:
                    result = await services.orchestrator.run(
                        body.messages, model=model, opts=opts, temperature=body.temperature,
                        max_tokens=body.max_tokens or body.max_completion_tokens, passthrough=body.passthrough(),
                        owner=api_key_id, stream_callback=on_chunk, on_trace=on_trace,
                        provider_keys=byok_keys or None)
                    await queue.put(("done", result))
                except Exception as exc:
                    await queue.put(("error", exc))
                finally:
                    if sem is not None:
                        sem.release()

            task = asyncio.create_task(execute_streamed())
            released_early = True  # Semaphore ownership transferred to execute_streamed()
            await trace_ready.wait()
            trace = trace_holder["trace"]
            return StreamingResponse(
                _stream_live(completion_id="chatcmpl-" + trace.id, created=created, model=body.model,
                             queue=queue, task=task, services=services, api_key_id=api_key_id),
                media_type="text/event-stream", headers={"x-neuroroute-trace-id": trace.id, **extra_headers})
        try:
            result = await services.orchestrator.run(
                body.messages, model=model, opts=opts, temperature=body.temperature,
                max_tokens=body.max_tokens or body.max_completion_tokens, passthrough=body.passthrough(),
                owner=api_key_id, provider_keys=byok_keys or None)
        except AllProvidersFailed as e:
            auth_errs = [a for a in e.attempts if a.get("error") in (400, 401, 403)]
            if byok_keys and auth_errs and len(auth_errs) == len([a for a in e.attempts if "error" in a]):
                raise HTTPException(401, {
                    "message": "supplied BYOK API key was rejected by the provider",
                    "tier": e.tier, "attempts": e.attempts,
                }) from e
            raise HTTPException(503, {"message": "all providers for this tier are unavailable or rate-limited",
                                      "tier": e.tier, "attempts": e.attempts}) from e
    finally:
        if sem is not None and not released_early:
            sem.release()

    trace = result.trace
    background.add_task(_persist, services, trace, api_key_id)

    completion_id = "chatcmpl-" + trace.id
    # Usage of the call that produced the returned answer; every internal call (verifier, escalations)
    # is itemised in the `neuroroute` trace block.
    answering = [s for s in trace.steps if s.kind in ("generate", "self_consistency", "repair") and s.status == "ok"]
    last = answering[-1] if answering else None
    usage = {"prompt_tokens": (last.tokens_in if last and last.tokens_in else trace.features.get("prompt_tokens", 0)),
             "completion_tokens": (last.tokens_out if last and last.tokens_out else estimate_tokens(result.answer))}
    usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
    headers = {"x-neuroroute-trace-id": trace.id, **extra_headers}
    extra = {"neuroroute": trace.summary()} if opts.return_trace else {}

    message = {"role": "assistant", "content": result.answer or (None if result.tool_calls else "")}
    if result.tool_calls:
        message["tool_calls"] = result.tool_calls
    return JSONResponse({
        "id": completion_id, "object": "chat.completion", "created": created, "model": body.model,
        "choices": [{"index": 0, "message": message, "finish_reason": result.finish_reason}],
        "usage": usage, **extra,
    }, headers=headers)


def _apply_demo_limits(request: Request, services, body: ChatRequest, *, ip: str | None = None) -> None:
    """Public demo key: per-IP and daily request caps, bounded output, no forced reasoning tier."""
    limiter = services.demo_limiter
    ip = ip or request_ips(request)[0]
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
        await repo.save_trace(services.persistence, trace, api_key_id)
    except Exception:
        log.exception("failed to persist trace %s", trace.id)
    services.events.publish({"type": "trace", "trace": trace.summary(), "owner": api_key_id,
                             "prompt_preview": trace.prompt_preview})


async def _stream_live(completion_id: str, created: int, model: str, queue: asyncio.Queue,
                       task: asyncio.Task, services, api_key_id: int | None):
    """Forward provider deltas when the plan has no checks; otherwise stream the checked answer at the end."""
    def chunk(delta: dict, finish: str | None = None, **more) -> str:
        return "data: " + json.dumps({"id": completion_id, "object": "chat.completion.chunk", "created": created,
                                      "model": model, "choices": [{"index": 0, "delta": delta,
                                                                   "finish_reason": finish}], **more}) + "\n\n"

    emitted = False
    yield chunk({"role": "assistant"})
    try:
        while True:
            kind, payload = await queue.get()
            if kind == "delta":
                emitted = True
                yield chunk({"content": payload})
                continue
            if kind == "error":
                if isinstance(payload, AllProvidersFailed):
                    err_msg = f"all providers for tier {payload.tier} are unavailable or rate-limited"
                else:
                    log.warning("stream execution error: %s", redact_secrets(str(payload)))
                    err_msg = "stream execution failed"
                yield "data: " + json.dumps({"error": {"message": err_msg, "type": "stream_error"}}) + "\n\n"
                yield "data: [DONE]\n\n"
                return
            result = payload
            if not emitted:
                for i in range(0, len(result.answer), 48):
                    yield chunk({"content": result.answer[i:i + 48]})
                    await asyncio.sleep(0)
            if result.tool_calls:
                yield chunk({"tool_calls": [{"index": i, **tc}
                                              for i, tc in enumerate(result.tool_calls)]})
            await _persist(services, result.trace, api_key_id)
            yield chunk({}, result.finish_reason, neuroroute=result.trace.summary())
            yield "data: [DONE]\n\n"
            return
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
