"""Rate limits for the public demo key (protects the free-tier provider quotas behind a public URL)."""

import time
from collections import deque
from datetime import UTC, datetime


class KeyedLimiter:
    """Per-key sliding minute window plus a per-key daily cap (accounts, login attempts)."""

    def __init__(self, per_minute: int, per_day: int = 0, window_s: float = 60, clock=time.monotonic):
        self.per_minute, self.per_day, self.window_s = per_minute, per_day, window_s
        self._clock = clock
        self._hits: dict[str, deque] = {}
        self._day = datetime.now(UTC).date()
        self._daily: dict[str, int] = {}

    def check(self, key: str) -> float | None:
        """Records a request. Returns None if allowed, else the number of seconds to wait."""
        today = datetime.now(UTC).date()
        if today != self._day:
            self._day, self._daily = today, {}
        if self.per_day and self._daily.get(key, 0) >= self.per_day:
            now = datetime.now(UTC)
            return float(86_400 - (now.hour * 3600 + now.minute * 60 + now.second))
        now = self._clock()
        q = self._hits.setdefault(key, deque())
        while q and now - q[0] > self.window_s:
            q.popleft()
        if self.per_minute and len(q) >= self.per_minute:
            return max(1.0, self.window_s - (now - q[0]))
        q.append(now)
        self._daily[key] = self._daily.get(key, 0) + 1
        if len(self._hits) > 10_000:  # forget idle keys
            for k in [k for k, v in self._hits.items() if not v or now - v[-1] > self.window_s][:5_000]:
                self._hits.pop(k, None)
        return None


class DemoLimiter:
    def __init__(self, per_ip_per_minute: int, daily_cap: int, clock=time.monotonic):
        self.per_ip = per_ip_per_minute
        self.daily_cap = daily_cap
        self._clock = clock
        self._hits: dict[str, deque] = {}
        self._day = datetime.now(UTC).date()
        self._today = 0

    def check(self, ip: str) -> float | None:
        """Records a request. Returns None if allowed, else the number of seconds to wait."""
        today = datetime.now(UTC).date()
        if today != self._day:
            self._day, self._today = today, 0
        if self._today >= self.daily_cap:
            now = datetime.now(UTC)
            return float(86_400 - (now.hour * 3600 + now.minute * 60 + now.second))
        now = self._clock()
        q = self._hits.setdefault(ip, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_ip:
            return max(1.0, 60 - (now - q[0]))
        q.append(now)
        self._today += 1
        if len(self._hits) > 10_000:  # forget idle clients
            for k in [k for k, v in self._hits.items() if not v or now - v[-1] > 60][:5_000]:
                self._hits.pop(k, None)
        return None

    def snapshot(self) -> dict:
        return {"per_ip_per_minute": self.per_ip, "daily_cap": self.daily_cap, "used_today": self._today}
