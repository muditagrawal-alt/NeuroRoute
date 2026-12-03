"""Free-tier quota tracking and per-model circuit breakers.

Free tiers are the scarce resource here, so the router checks this before every call and
fails over to an equivalent model on another provider when a model is rate-limited.
"""

import time
from collections import deque
from dataclasses import dataclass, field

from app.core.security import redact_secrets
from app.providers.registry import ModelRef

DAY_S = 86_400


@dataclass
class _ModelState:
    minute: deque = field(default_factory=deque)
    minute_tokens: deque = field(default_factory=deque)  # (timestamp, tokens)
    day_start: float = 0.0
    day_count: int = 0
    failures: int = 0
    open_until: float = 0.0
    last_error: str | None = None
    calls: int = 0


class QuotaManager:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._state: dict[str, _ModelState] = {}

    def _get(self, ref: ModelRef) -> _ModelState:
        st = self._state.setdefault(ref.key, _ModelState(day_start=self._clock()))
        now = self._clock()
        while st.minute and now - st.minute[0] > 60:
            st.minute.popleft()
        while st.minute_tokens and now - st.minute_tokens[0][0] > 60:
            st.minute_tokens.popleft()
        if now - st.day_start > DAY_S:
            st.day_start, st.day_count = now, 0
        return st

    def available(self, ref: ModelRef, expected_tokens: int = 0) -> bool:
        st = self._get(ref)
        if self._clock() < st.open_until:
            return False
        if ref.rpm and len(st.minute) >= ref.rpm:
            return False
        if ref.tpm and sum(t for _, t in st.minute_tokens) + expected_tokens > ref.tpm:
            return False
        if ref.rpd and st.day_count >= ref.rpd:
            return False
        return True

    def acquire(self, ref: ModelRef) -> None:
        st = self._get(ref)
        st.minute.append(self._clock())
        st.day_count += 1
        st.calls += 1

    def on_success(self, ref: ModelRef, headers: dict[str, str] | None = None, tokens: int = 0) -> None:
        st = self._get(ref)
        st.failures = 0
        if tokens:
            st.minute_tokens.append((self._clock(), tokens))
        headers = headers or {}
        remaining = headers.get("x-ratelimit-remaining-requests")
        if remaining is not None and remaining.strip() == "0":
            st.open_until = self._clock() + _parse_reset(headers.get("x-ratelimit-reset-requests"))
        # Token budget nearly spent (Groq: tokens/minute) → rest this model until the window resets.
        remaining_tokens = headers.get("x-ratelimit-remaining-tokens")
        if remaining_tokens is not None and ref.tpm:
            try:
                if int(float(remaining_tokens)) < min(1500, ref.tpm // 5):
                    st.open_until = max(st.open_until,
                                        self._clock() + _parse_reset(headers.get("x-ratelimit-reset-tokens")))
            except ValueError:
                pass

    def on_failure(self, ref: ModelRef, status: int, message: str = "", retry_after: float | None = None) -> None:
        st = self._get(ref)
        st.last_error = f"{status}: {redact_secrets(message)[:200]}"
        if status == 429:
            st.open_until = self._clock() + (retry_after if retry_after and retry_after > 0 else 60)
            return
        if status == 400:
            # 400 is request-specific (e.g. minimum image size or tool formatting); do not trip the circuit.
            return
        st.failures += 1
        if st.failures >= 3 or status in (401, 403, 404):
            # Bad key / unknown model will not fix itself quickly.
            st.open_until = self._clock() + (600 if status in (401, 403, 404) else 30)
            st.failures = 0

    def snapshot(self) -> list[dict]:
        now = self._clock()
        out = []
        for key, st in self._state.items():
            out.append({
                "model": key,
                "calls": st.calls,
                "last_minute": len(st.minute),
                "tokens_last_minute": sum(t for _, t in st.minute_tokens),
                "today": st.day_count,
                "circuit": "open" if now < st.open_until else "closed",
                "reopens_in_s": max(0, round(st.open_until - now)),
                "last_error": st.last_error,
            })
        return sorted(out, key=lambda r: r["model"])


def _parse_reset(value: str | None) -> float:
    """Groq-style reset values look like '2m59.56s', '7.66s' or '120ms'."""
    if not value:
        return 60.0
    total, num = 0.0, ""
    i = 0
    while i < len(value):
        ch = value[i]
        if ch.isdigit() or ch == ".":
            num += ch
        elif value.startswith("ms", i):
            total += float(num or 0) / 1000
            num = ""
            i += 1
        elif ch in "hms":
            total += float(num or 0) * {"h": 3600, "m": 60, "s": 1}[ch]
            num = ""
        i += 1
    return total or 60.0
