"""Provider layer: quota manager, rate-limit headers, circuit breakers, registry expansion,
per-model timeouts with failover, token-logprob summaries."""

import pytest

from app.providers.pool import summarize_logprobs
from app.providers.quota import QuotaManager, _parse_reset
from app.providers.registry import ModelRef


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


def test_logprob_summary_focuses_on_answer_span():
    toks = [{"token": "Working", "logprob": -0.01}, {"token": " out.", "logprob": -0.01},
            {"token": " Answer", "logprob": -0.01}, {"token": ":", "logprob": -0.01},
            {"token": " 4", "logprob": -1.2}, {"token": "2", "logprob": -0.9}]
    s = summarize_logprobs(toks, "")
    assert s["n_tokens"] == 6
    assert s["answer_prob"] < 0.5 < s["mean_prob"]
    assert summarize_logprobs([], "") is None
