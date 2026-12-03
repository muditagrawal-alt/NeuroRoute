"""Rate limits and free hosted call caps (protects free-tier host provider quotas before BYOK)."""

import asyncio
import time
from collections import deque
from datetime import UTC, datetime

from app.db import repo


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
    def __init__(self, per_ip_per_minute: int, daily_cap: int, clock=time.monotonic, free_per_ip: int = 0):
        self.per_ip = per_ip_per_minute
        self.daily_cap = daily_cap
        self.free_per_ip = max(0, int(free_per_ip))
        self._clock = clock
        self._hits: dict[str, deque] = {}
        self._free: dict[str, int] = {}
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

    def free_status(self, ip: str) -> dict[str, int] | None:
        """Current hosted free-call budget for one anonymous visitor IP."""
        if self.free_per_ip <= 0:
            return None
        used = self._free.get(ip, 0)
        return {"limit": self.free_per_ip, "used": used, "remaining": max(0, self.free_per_ip - used)}

    def consume_free(self, ip: str) -> tuple[bool, int, int]:
        """Record one hosted free call for an IP. Returns (allowed, used, remaining)."""
        if self.free_per_ip <= 0:
            return True, 0, 0
        used = self._free.get(ip, 0)
        if used >= self.free_per_ip:
            return False, used, 0
        used += 1
        self._free[ip] = used
        if len(self._free) > 50_000:
            for k in list(self._free.keys())[:10_000]:
                self._free.pop(k, None)
        return True, used, max(0, self.free_per_ip - used)

    def snapshot(self) -> dict:
        return {"per_ip_per_minute": self.per_ip, "daily_cap": self.daily_cap,
                "used_today": self._today, "free_per_ip": self.free_per_ip}


async def _read_free_count(persistence, user_id: int) -> int:
    raw = await repo.get_setting(persistence, f"free_calls:u:{user_id}", 0)
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 0


class FreeCallTracker:
    """Persistent per-user cap on hosted free API calls before BYOK is required."""

    def __init__(self, limit: int):
        self.limit = max(0, int(limit))
        self._locks: dict[int, asyncio.Lock] = {}

    def _lock(self, user_id: int) -> asyncio.Lock:
        lock = self._locks.get(user_id)
        if lock is None:
            if len(self._locks) > 10_000:
                self._locks.clear()
            lock = asyncio.Lock()
            self._locks[user_id] = lock
        return lock

    async def status(self, persistence, user_id: int) -> dict[str, int] | None:
        if self.limit <= 0 or persistence is None:
            return None
        used = await _read_free_count(persistence, user_id)
        return {"limit": self.limit, "used": used, "remaining": max(0, self.limit - used)}

    async def consume(self, persistence, user_id: int) -> tuple[bool, int, int]:
        """Atomically increment hosted call count for user_id if under limit."""
        if self.limit <= 0 or persistence is None:
            return True, 0, 0
        async with self._lock(user_id):
            used = await _read_free_count(persistence, user_id)
            if used >= self.limit:
                return False, used, 0
            used += 1
            await repo.set_setting(persistence, f"free_calls:u:{user_id}", used)
            return True, used, max(0, self.limit - used)

    async def reset(self, persistence, user_id: int) -> None:
        """Clear any stored call count for user_id so deleted/reused IDs never inherit old quotas."""
        if persistence is None:
            return
        async with self._lock(user_id):
            await repo.set_setting(persistence, f"free_calls:u:{user_id}", 0)
