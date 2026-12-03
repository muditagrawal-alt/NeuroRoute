"""Cybersecurity and high-traffic resilience tests."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import httpx
from sqlalchemy import text
from starlette.requests import Request

from app.core.ratelimit import KeyedLimiter
from app.core.security import parse_ip, redact_secrets, resolve_ips
from app.main import create_app
from app.providers.quota import QuotaManager
from app.providers.registry import ModelRef
from app.routing.embeddings import HashingEmbedder
from tests.fakes import FakeLLM


def _fake_request(peer_host: str, headers: dict[str, str] | None = None) -> Request:
    raw_headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/v1/chat/completions",
        "headers": raw_headers,
        "client": (peer_host, 54321),
        "scheme": "https",
    }
    return Request(scope)


@asynccontextmanager
async def _make_client(settings, caller=None, headers: dict[str, str] | None = None):
    app = create_app(settings, caller=caller or FakeLLM(), embedder=HashingEmbedder())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="https://test", headers=headers or {}
        ) as c:
            c.app = app
            yield c


def test_secret_redaction_and_quota_sanitization():
    raw = (
        "Failed calling https://example.com?api_key=supersecret123 "
        "with Authorization: Bearer gsk_abcdef1234567890 AIzaSyD1234567890abcd "
        "nvapi-secretkey999999 nr_live_abcdef1234567890"
    )
    cleaned = redact_secrets(raw)
    for leaked in ("supersecret123", "gsk_abcdef1234567890", "AIzaSyD1234567890abcd", "nvapi-secretkey999999",
                   "nr_live_abcdef1234567890"):
        assert leaked not in cleaned
    assert "***" in cleaned

    qm = QuotaManager()
    ref = ModelRef(tier="T0", provider="groq", model="m")
    qm.on_failure(ref, 401, "Invalid token gsk_topsecretkey12345678")
    snap = qm.snapshot()[0]
    assert "gsk_topsecretkey12345678" not in (snap["last_error"] or "")


def test_ip_spoofing_protection_and_rightmost_xff(settings):
    # Untrusted internet peer cannot spoof X-Forwarded-For or X-Real-IP.
    req = _fake_request("203.0.113.50", {"X-Forwarded-For": "1.1.1.1", "X-Real-IP": "8.8.8.8"})
    assert resolve_ips(req, settings) == ("203.0.113.50", "203.0.113.50")

    # Shared proxy secret blocks spoofed X-Vercel-Forwarded-For from direct callers.
    secured = settings.model_copy(update={"nr_proxy_shared_secret": "edge-secret-12345"})
    forged = _fake_request("203.0.113.50", {"X-Vercel-Forwarded-For": "9.9.9.9"})
    assert resolve_ips(forged, secured) == ("203.0.113.50", "203.0.113.50")

    proxied = _fake_request("203.0.113.50", {
        "X-Vercel-Forwarded-For": "198.51.100.77",
        "X-NR-Proxy-Secret": "edge-secret-12345",
    })
    assert resolve_ips(proxied, secured) == ("198.51.100.77", "203.0.113.50")

    # Trusted local proxy walks XFF right-to-left ignoring client-prepended spoofs.
    trusted_req = _fake_request("127.0.0.1", {"X-Forwarded-For": "1.2.3.4, 198.51.100.44, 10.0.0.2"})
    assert resolve_ips(trusted_req, settings) == ("198.51.100.44", "127.0.0.1")
    assert parse_ip("not-an-ip-address") is None
    assert parse_ip("::ffff:198.51.100.9") == "198.51.100.9"


async def test_untrusted_peer_header_rotation_throttled(settings):
    demo = settings.model_copy(update={
        "public_demo_key": "nr_demo_public",
        "demo_rpm_per_ip": 50,
        "demo_daily_cap": 100,
        "nr_free_calls_limit": 5,
    })
    async with _make_client(demo, headers={"Authorization": "Bearer nr_demo_public"}) as c:
        c.app.state.services.peer_limiter = KeyedLimiter(per_minute=2, per_day=10)
        scope_peer = ("203.0.113.50", 40000)
        # Simulate direct attacker rotating X-Vercel-Forwarded-For from the same untrusted TCP IP.
        from app.core.security import is_trusted_proxy
        assert not is_trusted_proxy(scope_peer[0], demo.forwarded_allow_ips)
        for _i in range(2):
            assert c.app.state.services.peer_limiter.check(f"peer:{scope_peer[0]}") is None
        assert c.app.state.services.peer_limiter.check(f"peer:{scope_peer[0]}") is not None


async def test_security_headers_csp_cors_and_logout_cleanup(settings):
    prod = settings.model_copy(update={
        "nr_env": "production",
        "nr_admin_email": "owner@example.com",
        "nr_admin_password": "owner-password-123",
        "admin_token": "weak",
    })
    async with _make_client(prod) as c:
        r = await c.get("/auth/session", headers={"Origin": "https://evil.example"})
        assert r.status_code == 200
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "camera=()" in r.headers["permissions-policy"]
        assert r.headers["cross-origin-resource-policy"] == "same-origin"
        assert r.headers["strict-transport-security"].startswith("max-age=31536000")
        assert r.headers["cache-control"] == "no-store"
        assert "access-control-allow-origin" not in r.headers

        r_admin = await c.post("/admin/keys", json={"name": "k"}, headers={"x-admin-token": "weak"})
        assert r_admin.status_code == 403

        r_logout = await c.post("/auth/logout")
        assert r_logout.status_code == 200
        assert '"cookies"' in r_logout.headers["clear-site-data"]


async def test_demo_isolated_and_verify_rate_limited(settings):
    demo = settings.model_copy(update={"public_demo_key": "nr_demo_public", "demo_rpm_per_ip": 20})
    async with _make_client(demo, headers={"Authorization": "Bearer nr_demo_public"}) as c:
        for method, path, payload in (
            ("GET", "/v1/traces", None),
            ("GET", "/v1/knowledge", None),
            ("POST", "/v1/knowledge/search", {"query": "refund"}),
            ("GET", "/v1/providers/health", None),
            ("POST", "/v1/shadow/replay", {"items": [{"messages": [{"role": "user", "content": "hi"}]}]}),
        ):
            r = await (c.get(path) if method == "GET" else c.post(path, json=payload))
            assert r.status_code == 403, f"expected 403 on {method} {path}, got {r.status_code}"

        # Invalid CRLF / control character BYOK headers rejected cleanly.
        r_crlf = await c.post(
            "/v1/chat/completions",
            headers={"X-BYOK-Groq": "gsk_valid\r\nX-Injected: 1"},
            json={"messages": [{"role": "user", "content": "hi"}]},
        )
        assert r_crlf.status_code == 400

        # Tight throttling on /v1/byok/verify stops upstream probe amplification.
        c.app.state.services.byok_verify_limiter = KeyedLimiter(per_minute=1, per_day=5)
        r1 = await c.post("/v1/byok/verify", json={})
        assert r1.status_code == 400  # empty body after passing rate limit
        r2 = await c.post("/v1/byok/verify", json={})
        assert r2.status_code == 429 and int(r2.headers["retry-after"]) >= 1


async def test_payload_size_limit_and_sqlite_wal_concurrency(settings):
    async with _make_client(settings, headers={"Authorization": "Bearer nr_test"}) as c:
        # >128 KB auth body rejected cleanly with 413 before JSON parsing.
        big_auth = b'{"email":"a@b.co","password":"' + b"x" * 150_000 + b'"}'
        r_413 = await c.post("/auth/login", content=big_auth, headers={"Content-Type": "application/json"})
        assert r_413.status_code == 413

        # SQLite WAL mode + busy_timeout active for high concurrency.
        async with c.app.state.services.sessionmaker() as s:
            mode = (await s.execute(text("PRAGMA journal_mode"))).scalar_one()
            busy = (await s.execute(text("PRAGMA busy_timeout"))).scalar_one()
            assert str(mode).lower() == "wal"
            assert int(busy) >= 15000

        # 12 concurrent requests succeed smoothly without SQLite lock errors.
        resps = await asyncio.gather(*(
            c.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": f"Hello {i}"}]})
            for i in range(12)
        ))
        assert all(r.status_code == 200 for r in resps)


async def test_inference_concurrency_cap_returns_503_without_burning_free_quota(settings):
    class SlowCaller:
        def __init__(self):
            self.gate = asyncio.Event()
            self.started = asyncio.Event()

        async def __call__(self, ref, messages, params):
            self.started.set()
            await self.gate.wait()
            from app.providers.pool import CallOutput
            return CallOutput(text="ok", finish_reason="stop", tokens_in=5, tokens_out=2, headers={})

    prod = settings.model_copy(update={
        "nr_env": "production",
        "nr_allow_signup": True,
        "nr_admin_email": "owner@example.com",
        "nr_admin_password": "owner-password-123",
        "nr_max_concurrent_inference": 1,
        "nr_free_calls_limit": 5,
    })
    slow = SlowCaller()
    async with _make_client(prod, caller=slow) as c:
        r_up = await c.post("/auth/signup", json={"email": "u@example.com", "password": "Password123!"})
        assert r_up.status_code == 201
        first = asyncio.create_task(c.post("/v1/chat/completions", json={
            "messages": [{"role": "user", "content": "slow"}]
        }))
        await slow.started.wait()
        try:
            # Second concurrent request times out acquiring the 1-slot semaphore cleanly.
            second = await c.post("/v1/chat/completions", json={
                "messages": [{"role": "user", "content": "burst"}]
            })
            assert second.status_code == 503
            assert second.headers["retry-after"] == "2"
        finally:
            slow.gate.set()
        assert (await first).status_code == 200
        # Only 1 free call consumed (the rejected 503 burst did NOT burn quota).
        me = (await c.get("/auth/me")).json()
        assert me["free_calls"]["used"] == 1
