"""Calls a tier, trying each candidate model in order with quota-aware failover."""

import hashlib
import math
import re
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import openai

from app.core.config import Settings
from app.core.messages import Message, all_text, estimate_tokens
from app.core.security import redact_secrets
from app.providers.quota import QuotaManager
from app.providers.registry import ModelRef, Registry, model_family


@dataclass
class CallOutput:
    text: str
    finish_reason: str | None
    tokens_in: int | None
    tokens_out: int | None
    headers: dict[str, str]
    # Summary of token logprobs when the provider returns them (see summarize_logprobs).
    logprobs: dict | None = None
    # Set by replaying callers (benchmark cache) so recorded latency is reported instead of ~0 ms.
    latency_ms: int | None = None
    # OpenAI-format tool calls when the request carried `tools` and the model chose to call one.
    tool_calls: list[dict] | None = None


@dataclass
class LLMResult:
    text: str
    tier: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    finish_reason: str | None
    attempts: list[dict]
    logprobs: dict | None = None
    tool_calls: list[dict] | None = None


class ProviderError(Exception):
    def __init__(self, status: int, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class AllProvidersFailed(Exception):
    def __init__(self, tier: str, attempts: list[dict]):
        super().__init__(f"no provider could serve tier {tier}: {attempts}")
        self.tier = tier
        self.attempts = attempts


# Only sent to models whose registry entry declares them (others reject unknown params).
MODEL_SPECIFIC_PARAMS = {"reasoning_effort"}
ANSWER_MARKER = re.compile(r"(final answer|answer)\s*[:：]", re.IGNORECASE)


def summarize_logprobs(content: list[dict] | None, text: str) -> dict | None:
    """Turn per-token logprobs into confidence features.

    `mean_prob`  — geometric-mean token probability over the whole answer.
    `answer_prob` — geometric mean over the final-answer span (after "Answer:") or the last 12
                    tokens; this is where a wrong answer usually shows hesitation.
    `min_prob`   — least confident token in the answer span.
    """
    if not content:
        return None
    lps = [t.get("logprob") for t in content if isinstance(t, dict) and t.get("logprob") is not None]
    if not lps:
        return None
    tokens = [t.get("token", "") for t in content if isinstance(t, dict) and t.get("logprob") is not None]
    span_start = max(0, len(lps) - 12)
    joined, offsets = "", []
    for tok in tokens:
        offsets.append(len(joined))
        joined += tok
    matches = list(ANSWER_MARKER.finditer(joined))
    if matches:
        cut = matches[-1].end()
        span_start = next((i for i, off in enumerate(offsets) if off >= cut), span_start)
    span = [lp for lp in lps[span_start:] if lp is not None] or lps
    return {
        "mean_prob": round(math.exp(sum(lps) / len(lps)), 4),
        "answer_prob": round(math.exp(sum(span) / len(span)), 4),
        "min_prob": round(math.exp(min(span)), 4),
        "n_tokens": len(lps),
    }

Caller = Callable[[ModelRef, list[Message], dict[str, Any]], Awaitable[CallOutput]]
StreamCaller = Callable[[ModelRef, list[Message], dict[str, Any], Callable[[str], Awaitable[None]]],
                        Awaitable[CallOutput]]


_ACTIVE_BYOK: ContextVar[dict[str, str] | None] = ContextVar("active_byok", default=None)


class ProviderPool:
    def __init__(self, settings: Settings, registry: Registry, quota: QuotaManager,
                 caller: Caller | None = None, stream_caller: StreamCaller | None = None):
        self.settings = settings
        self.registry = registry
        self.quota = quota
        self._clients: dict[str, openai.AsyncOpenAI] = {}
        self._byok_clients: OrderedDict[tuple[str, str], openai.AsyncOpenAI] = OrderedDict()
        self._caller = caller or self._openai_call
        self._stream_caller = stream_caller or getattr(caller, "stream", None) or self._openai_stream_call

    def _client(self, provider: str) -> openai.AsyncOpenAI:
        byok = _ACTIVE_BYOK.get()
        if byok is not None:
            raw_key = byok.get(provider)
            if not raw_key:
                raise ProviderError(401, f"no BYOK API key provided for provider '{provider}'")
            cache_key = (provider, hashlib.sha256(raw_key.encode()).hexdigest())
            client = self._byok_clients.get(cache_key)
            if client is not None:
                self._byok_clients.move_to_end(cache_key)
                return client
            cfg = self.registry.providers[provider]
            client = openai.AsyncOpenAI(
                base_url=cfg.base_url,
                api_key=raw_key,
                default_headers=cfg.extra_headers or None,
                max_retries=0,
                timeout=self.settings.nr_request_timeout_s,
            )
            self._byok_clients[cache_key] = client
            if len(self._byok_clients) > 256:
                _, evicted = self._byok_clients.popitem(last=False)
                close_coro = getattr(evicted, "close", None)
                if callable(close_coro):
                    import asyncio
                    try:
                        asyncio.get_running_loop().create_task(close_coro())
                    except RuntimeError:
                        pass
            return client
        if provider not in self._clients:
            cfg = self.registry.providers[provider]
            self._clients[provider] = openai.AsyncOpenAI(
                base_url=cfg.base_url,
                api_key=self.settings.key_for(cfg.key_env) or "local",
                default_headers=cfg.extra_headers or None,
                max_retries=0,  # failover is handled here, across providers
                timeout=self.settings.nr_request_timeout_s,
            )
        return self._clients[provider]

    async def _openai_call(self, ref: ModelRef, messages: list[Message], params: dict) -> CallOutput:
        try:
            raw = await self._client(ref.provider).chat.completions.with_raw_response.create(
                model=ref.model, messages=messages, **params)
        except openai.APIStatusError as e:
            retry_after = None
            try:
                retry_after = float(e.response.headers.get("retry-after", "") or 0) or None
            except (ValueError, AttributeError):
                pass
            raise ProviderError(e.status_code, redact_secrets(str(e)), retry_after) from e
        except (openai.APITimeoutError, openai.APIConnectionError) as e:
            raise ProviderError(0, redact_secrets(str(e))) from e
        completion = raw.parse()
        choice = completion.choices[0]
        usage = completion.usage
        text = choice.message.content or ""
        tool_calls = ([tc.model_dump(exclude_none=True) for tc in choice.message.tool_calls]
                      if getattr(choice.message, "tool_calls", None) else None)
        lp = None
        if getattr(choice, "logprobs", None) is not None and choice.logprobs.content:
            lp = summarize_logprobs([t.model_dump() for t in choice.logprobs.content], text)
        return CallOutput(
            text=text,
            finish_reason=choice.finish_reason,
            tokens_in=usage.prompt_tokens if usage else None,
            tokens_out=usage.completion_tokens if usage else None,
            headers={k.lower(): v for k, v in raw.headers.items()},
            logprobs=lp,
            tool_calls=tool_calls,
        )

    async def _openai_stream_call(self, ref: ModelRef, messages: list[Message], params: dict,
                                  on_chunk: Callable[[str], Awaitable[None]]) -> CallOutput:
        try:
            stream = await self._client(ref.provider).chat.completions.create(
                model=ref.model, messages=messages, stream=True, **params)
            pieces, finish_reason = [], None
            async for event in stream:
                if not event.choices:
                    continue
                choice = event.choices[0]
                delta = choice.delta.content
                if isinstance(delta, str) and delta:
                    pieces.append(delta)
                    await on_chunk(delta)
                if choice.finish_reason:
                    finish_reason = choice.finish_reason
            text = "".join(pieces)
            return CallOutput(text=text, finish_reason=finish_reason,
                              tokens_in=estimate_tokens(all_text(messages)),
                              tokens_out=estimate_tokens(text),
                              headers={k.lower(): v for k, v in stream.response.headers.items()})
        except openai.APIStatusError as e:
            retry_after = None
            try:
                retry_after = float(e.response.headers.get("retry-after", "") or 0) or None
            except (ValueError, AttributeError):
                pass
            raise ProviderError(e.status_code, redact_secrets(str(e)), retry_after) from e
        except (openai.APITimeoutError, openai.APIConnectionError) as e:
            raise ProviderError(0, redact_secrets(str(e))) from e

    async def stream_complete(self, tier: str, messages: list[Message],
                              on_chunk: Callable[[str], Awaitable[None]], *,
                              required_modalities: set[str] | None = None,
                              provider_keys: dict[str, str] | None = None,
                              **params: Any) -> LLMResult:
        """Stream one answer, failing over only before any text has reached the client."""
        use_byok = bool(provider_keys)
        reg = self.registry.with_keys(provider_keys) if use_byok else self.registry
        use_quota = not use_byok
        attempts: list[dict] = []
        expected = estimate_tokens(all_text(messages)) + int(params.get("max_tokens") or 512) // 2
        token = _ACTIVE_BYOK.set(provider_keys if use_byok else None)
        try:
            for ref in reg.candidates(tier, required_modalities):
                if use_quota and not self.quota.available(ref, expected):
                    attempts.append({"model": ref.key, "skipped": "quota_or_circuit"})
                    continue
                if use_quota:
                    self.quota.acquire(ref)
                call_params = {**ref.params, **{
                    k: v for k, v in params.items()
                    if v is not None and (k not in MODEL_SPECIFIC_PARAMS or k in ref.params)}}
                call_params.pop("logprobs", None)  # provider logprobs commonly conflict with streaming
                if ref.timeout_s:
                    call_params["timeout"] = ref.timeout_s
                started = time.perf_counter()
                pieces: list[str] = []

                async def collect(chunk: str, _pieces=pieces) -> None:
                    _pieces.append(chunk)
                    await on_chunk(chunk)

                try:
                    out = await self._stream_caller(ref, messages, call_params, collect)
                except ProviderError as e:
                    if use_quota:
                        self.quota.on_failure(ref, e.status, str(e), e.retry_after)
                    attempts.append({"model": ref.key, "error": e.status})
                    if pieces:
                        raise AllProvidersFailed(tier, attempts) from e
                    continue
                except Exception as e:
                    if use_quota:
                        self.quota.on_failure(ref, 0, str(e))
                    attempts.append({"model": ref.key, "error": 0})
                    if pieces:
                        raise AllProvidersFailed(tier, attempts) from e
                    continue
                latency = int((time.perf_counter() - started) * 1000)
                used_in = out.tokens_in or estimate_tokens(all_text(messages))
                used_out = out.tokens_out or estimate_tokens(out.text)
                used = used_in + used_out
                if use_quota:
                    self.quota.on_success(ref, out.headers, used)
                attempts.append({"model": ref.key, "ok": True})
                return LLMResult(text=out.text, tier=tier, provider=ref.provider, model=ref.model,
                                 tokens_in=out.tokens_in or estimate_tokens(all_text(messages)),
                                 tokens_out=out.tokens_out or estimate_tokens(out.text), latency_ms=latency,
                                 finish_reason=out.finish_reason, attempts=attempts, logprobs=None,
                                 tool_calls=out.tool_calls)
            raise AllProvidersFailed(tier, attempts)
        finally:
            _ACTIVE_BYOK.reset(token)

    async def complete(self, tier: str, messages: list[Message], *, required_modalities: set[str] | None = None,
                       exclude_family: str | None = None, provider_keys: dict[str, str] | None = None,
                       **params: Any) -> LLMResult:
        use_byok = bool(provider_keys)
        reg = self.registry.with_keys(provider_keys) if use_byok else self.registry
        use_quota = not use_byok
        attempts: list[dict] = []
        expected = estimate_tokens(all_text(messages)) + int(params.get("max_tokens") or 512) // 2
        all_candidates = reg.candidates(tier, required_modalities)
        if exclude_family:
            candidates = [ref for ref in all_candidates if model_family(ref.model) != exclude_family]
            fallback = [ref for ref in all_candidates if model_family(ref.model) == exclude_family]
        else:
            candidates, fallback = all_candidates, []
        fallback_started = False
        token = _ACTIVE_BYOK.set(provider_keys if use_byok else None)
        try:
            for ref in [*candidates, *fallback]:
                if ref in fallback and not fallback_started:
                    # Preserve availability if every independent verifier is unavailable, while making
                    # the correlated fallback visible in the trace.
                    attempts.append({"skipped_family_exclusion": exclude_family,
                                     "reason": "independent verifier unavailable"})
                    fallback_started = True
                if use_quota and not self.quota.available(ref, expected):
                    attempts.append({"model": ref.key, "skipped": "quota_or_circuit"})
                    continue
                if use_quota:
                    self.quota.acquire(ref)
                call_params = {**ref.params, **{
                    k: v for k, v in params.items()
                    if v is not None and (k not in MODEL_SPECIFIC_PARAMS or k in ref.params)}}
                if reg.providers[ref.provider].logprobs and "tools" not in call_params:
                    call_params.setdefault("logprobs", True)
                if ref.timeout_s:
                    call_params["timeout"] = ref.timeout_s  # per-request option of the OpenAI client
                start = time.perf_counter()
                try:
                    out = await self._caller(ref, messages, call_params)
                except ProviderError as e:
                    if use_quota:
                        self.quota.on_failure(ref, e.status, str(e), e.retry_after)
                    attempts.append({"model": ref.key, "error": e.status})
                    continue
                latency_ms = out.latency_ms if out.latency_ms is not None else int((time.perf_counter() - start) * 1000)
                used = ((out.tokens_in or estimate_tokens(all_text(messages)))
                        + (out.tokens_out or estimate_tokens(out.text)))
                if use_quota:
                    self.quota.on_success(ref, out.headers, used)
                attempts.append({"model": ref.key, "ok": True})
                return LLMResult(
                    text=out.text,
                    tier=tier,
                    provider=ref.provider,
                    model=ref.model,
                    tokens_in=out.tokens_in or estimate_tokens(all_text(messages)),
                    tokens_out=out.tokens_out or estimate_tokens(out.text),
                    latency_ms=latency_ms,
                    finish_reason=out.finish_reason,
                    attempts=attempts,
                    logprobs=out.logprobs,
                    tool_calls=out.tool_calls,
                )
            raise AllProvidersFailed(tier, attempts)
        finally:
            _ACTIVE_BYOK.reset(token)
