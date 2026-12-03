"""Provider layer: quota manager, rate-limit headers, circuit breakers, registry expansion,
per-model timeouts with failover, token-logprob summaries."""

import pytest

from app.providers.pool import summarize_logprobs
from app.providers.quota import QuotaManager, _parse_reset
from app.providers.registry import ModelRef, model_family


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_quota_rpm_and_circuit():
    clock = Clock()
    q = QuotaManager(clock=clock)
    ref = ModelRef(tier="T0", provider="groq", model="m", rpm=2)
    q.acquire(ref)
    q.acquire(ref)
    assert not q.available(ref)
    clock.t += 61
    assert q.available(ref)
    q.on_failure(ref, 429)
    assert not q.available(ref)
    clock.t += 61
    assert q.available(ref)


def test_family_keys_are_provider_independent():
    assert model_family("gemini-3.5-flash") == model_family("google/gemini-3.5-flash-lite") == "gemini"
    assert model_family("openai/gpt-oss-120b") == model_family("gpt-oss-20b") == "gpt-oss"
    assert model_family("qwen3.5:9b") == "qwen"
def test_quota_reads_remaining_header():
    clock = Clock()
    q = QuotaManager(clock=clock)
    ref = ModelRef(tier="T0", provider="groq", model="m")
    q.on_success(ref, {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "2m0.5s"})
    assert not q.available(ref)
    clock.t += 121
    assert q.available(ref)


@pytest.mark.parametrize("value,expected", [("7.66s", 7.66), ("2m59.56s", 179.56), ("120ms", 0.12),
                                            ("1h", 3600), (None, 60)])
def test_parse_reset(value, expected):
    assert _parse_reset(value) == pytest.approx(expected)


def test_quota_tokens_per_minute_and_headers():
    clock = Clock()
    q = QuotaManager(clock=clock)
    ref = ModelRef(tier="T0", provider="groq", model="m", tpm=8000)
    q.on_success(ref, {}, tokens=7000)
    assert q.available(ref, expected_tokens=500)
    assert not q.available(ref, expected_tokens=1500)  # would exceed the token budget
    clock.t += 61
    assert q.available(ref, expected_tokens=1500)
    # Provider says only 900 tokens are left this minute → rest until its reset time.
    q.on_success(ref, {"x-ratelimit-remaining-tokens": "900", "x-ratelimit-reset-tokens": "18.2s"}, tokens=10)
    assert not q.available(ref)
    clock.t += 19
    assert q.available(ref)
    q.on_failure(ref, 429, "slow down", retry_after=5)
    assert not q.available(ref)
    clock.t += 6
    assert q.available(ref)


def test_registry_expands_env_placeholders(monkeypatch):
    from app.core.config import Settings
    from app.providers.registry import expand

    s = Settings(_env_file=None, ollama_base_url="http://gpu-box:11434")
    assert expand("${OLLAMA_BASE_URL:-http://localhost:11434}/v1", s) == "http://gpu-box:11434/v1"
    monkeypatch.setenv("CUSTOM_HOST", "http://h")
    assert expand("${CUSTOM_HOST}/v1", s) == "http://h/v1"
    assert expand("${MISSING_X:-http://d}/v1", s) == "http://d/v1"


async def test_slow_model_times_out_and_fails_over():
    from app.core.config import Settings
    from app.providers.pool import CallOutput, ProviderError, ProviderPool
    from app.providers.quota import QuotaManager
    from app.providers.registry import ModelRef, ProviderConfig, Registry

    seen = []

    async def caller(ref, messages, params):
        seen.append((ref.key, params.get("timeout")))
        if ref.model == "slow":
            raise ProviderError(0, "timed out")
        return CallOutput(text="ok", finish_reason="stop", tokens_in=1, tokens_out=1, headers={})

    providers = {"a": ProviderConfig(name="a", base_url="http://a", requires_key=False)}
    tiers = {"J": [ModelRef(tier="J", provider="a", model="slow", timeout_s=10),
                   ModelRef(tier="J", provider="a", model="ok")]}
    reg = Registry(providers, tiers, {"a"})
    pool = ProviderPool(Settings(_env_file=None), reg, QuotaManager(), caller=caller)
    res = await pool.complete("J", [{"role": "user", "content": "x"}])
    assert res.model == "ok" and seen == [("a/slow", 10), ("a/ok", None)]


async def test_verifier_uses_visible_same_family_fallback_if_independent_models_fail():
    from app.core.config import Settings
    from app.providers.pool import CallOutput, ProviderError, ProviderPool
    from app.providers.quota import QuotaManager
    from app.providers.registry import ModelRef, ProviderConfig, Registry

    async def caller(ref, messages, params):
        if ref.model.startswith("gemini"):
            raise ProviderError(503, "unavailable")
        return CallOutput(text="checked", finish_reason="stop", tokens_in=1, tokens_out=1, headers={})

    providers = {"p": ProviderConfig(name="p", base_url="http://p", requires_key=False)}
    tiers = {"J": [ModelRef(tier="J", provider="p", model="gemini-flash"),
                    ModelRef(tier="J", provider="p", model="qwen3.5:9b")]}
    registry = Registry(providers, tiers, {"p"})
    pool = ProviderPool(Settings(_env_file=None), registry, QuotaManager(), caller=caller)
    result = await pool.complete("J", [{"role": "user", "content": "verify this"}],
                                 exclude_family="qwen")

    assert result.model == "qwen3.5:9b"
    assert result.attempts[0] == {"model": "p/gemini-flash", "error": 503}
    assert result.attempts[1]["skipped_family_exclusion"] == "qwen"


async def test_streaming_preserves_provider_quota_headers():
    from app.core.config import Settings
    from app.providers.pool import CallOutput, ProviderPool
    from app.providers.quota import QuotaManager
    from app.providers.registry import ModelRef, ProviderConfig, Registry

    ref = ModelRef(tier="T0", provider="p", model="small", rpm=10)
    providers = {"p": ProviderConfig(name="p", base_url="http://p", requires_key=False)}
    registry = Registry(providers, {"T0": [ref]}, {"p"})
    quota = QuotaManager()

    async def stream_caller(model, messages, params, on_chunk):
        await on_chunk("partial")
        return CallOutput(text="partial", finish_reason="stop", tokens_in=1, tokens_out=1,
                          headers={"x-ratelimit-remaining-requests": "0",
                                   "x-ratelimit-reset-requests": "60s"})

    async def on_chunk(_):
        pass

    pool = ProviderPool(Settings(_env_file=None), registry, quota, stream_caller=stream_caller)
    await pool.stream_complete("T0", [{"role": "user", "content": "hi"}], on_chunk)

    assert not quota.available(ref)


def test_logprob_summary_focuses_on_answer_span():
    toks = [{"token": "Working", "logprob": -0.01}, {"token": " out.", "logprob": -0.01},
            {"token": " Answer", "logprob": -0.01}, {"token": ":", "logprob": -0.01},
            {"token": " 4", "logprob": -1.2}, {"token": "2", "logprob": -0.9}]
    s = summarize_logprobs(toks, "")
    assert s["n_tokens"] == 6
    assert s["answer_prob"] < 0.5 < s["mean_prob"]
    assert summarize_logprobs([], "") is None


def test_quota_does_not_open_circuit_on_400():
    clock = Clock()
    q = QuotaManager(clock=clock)
    ref = ModelRef(tier="V", provider="groq", model="m")
    for _ in range(5):
        q.on_failure(ref, 400, "invalid image size")
    assert q.available(ref)
    for _ in range(3):
        q.on_failure(ref, 503, "unavailable")
    assert not q.available(ref)
