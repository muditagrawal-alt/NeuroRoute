"""Calls a tier, trying each candidate model in order with quota-aware failover."""

import math
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import openai

from app.core.config import Settings
from app.core.messages import Message, all_text, estimate_tokens
from app.providers.quota import QuotaManager
from app.providers.registry import ModelRef, Registry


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


class ProviderPool:
    def __init__(self, settings: Settings, registry: Registry, quota: QuotaManager,
                 caller: Caller | None = None):
        self.settings = settings
        self.registry = registry
        self.quota = quota
        self._clients: dict[str, openai.AsyncOpenAI] = {}
        self._caller = caller or self._openai_call

    def _client(self, provider: str) -> openai.AsyncOpenAI:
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
            raise ProviderError(e.status_code, str(e), retry_after) from e
        except (openai.APITimeoutError, openai.APIConnectionError) as e:
            raise ProviderError(0, str(e)) from e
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

    async def complete(self, tier: str, messages: list[Message], **params: Any) -> LLMResult:
        attempts: list[dict] = []
        expected = estimate_tokens(all_text(messages)) + int(params.get("max_tokens") or 512) // 2
        for ref in self.registry.candidates(tier):
            if not self.quota.available(ref, expected):
                attempts.append({"model": ref.key, "skipped": "quota_or_circuit"})
                continue
            self.quota.acquire(ref)
            call_params = {**ref.params, **{
                k: v for k, v in params.items()
                if v is not None and (k not in MODEL_SPECIFIC_PARAMS or k in ref.params)}}
            if self.registry.providers[ref.provider].logprobs and "tools" not in call_params:
                call_params.setdefault("logprobs", True)
            if ref.timeout_s:
                call_params["timeout"] = ref.timeout_s  # per-request option of the OpenAI client
            start = time.perf_counter()
            try:
                out = await self._caller(ref, messages, call_params)
            except ProviderError as e:
                self.quota.on_failure(ref, e.status, str(e), e.retry_after)
                attempts.append({"model": ref.key, "error": e.status})
                continue
            latency_ms = out.latency_ms if out.latency_ms is not None else int((time.perf_counter() - start) * 1000)
            used = ((out.tokens_in or estimate_tokens(all_text(messages)))
                    + (out.tokens_out or estimate_tokens(out.text)))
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
