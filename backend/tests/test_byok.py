from pathlib import Path

import httpx
import openai
import pytest

from app.core.config import Settings
from app.main import create_app
from app.providers.pool import AllProvidersFailed, CallOutput, ProviderError, ProviderPool
from app.providers.quota import QuotaManager
from app.providers.registry import Registry
from app.routing.embeddings import HashingEmbedder


class _OkCaller:
    """Offline model stub returning high-confidence text with optional failure simulation."""

    def __init__(self, fail_for_key: dict[str, int] | None = None):
        self.calls: list[tuple[str, str]] = []
        self.fail_for_key = fail_for_key or {}

    async def __call__(self, ref, messages, params) -> CallOutput:
        self.calls.append((ref.provider, ref.model))
        from app.providers.pool import _ACTIVE_BYOK

        byok = _ACTIVE_BYOK.get() or {}
        used_key = byok.get(ref.provider, "host")
        if used_key in self.fail_for_key:
            raise ProviderError(self.fail_for_key[used_key], "simulated provider error")
        return CallOutput(
            text='{"ok": true, "score": 0.96, "issues": []}' if ref.model.startswith("judge") else "Answer ok.",
            finish_reason="stop",
            tokens_in=12,
            tokens_out=6,
            headers={},
        )


def _prod_settings(tmp_path: Path, **over) -> Settings:
    defaults = dict(
        _env_file=None,
        nr_env="production",
        groq_api_key="host-groq",
        gemini_api_key="host-gemini",
        nvidia_api_key="host-nvidia",
        nr_models_file=str(Path(__file__).parent / "models.test.yaml"),
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'byok.db'}",
        admin_token="adm_test_tok",
        nr_admin_email="owner@example.com",
        nr_admin_password="OwnerPassword123!",
        public_demo_key="nr_demo_public",
        demo_rpm_per_ip=30,
        user_rpm=30,
        nr_allow_signup=True,
        nr_enable_web_search=False,
        nr_cache_enabled=False,
        artifacts_dir=tmp_path / "artifacts",
    )
    defaults.update(over)
    return Settings(**defaults)


def test_free_calls_limit_defaults(tmp_path: Path):
    prod = Settings(_env_file=None, nr_env="production", artifacts_dir=tmp_path / "a")
    dev = Settings(_env_file=None, nr_env="development", artifacts_dir=tmp_path / "b")
    custom = Settings(_env_file=None, nr_env="production", nr_free_calls_limit=9, artifacts_dir=tmp_path / "c")
    assert prod.free_calls_limit == 5
    assert dev.free_calls_limit == 0
    assert custom.free_calls_limit == 9


async def test_member_five_call_limit_persists_and_allows_byok(tmp_path: Path):
    caller = _OkCaller(fail_for_key={"bad-user-key": 401})
    s = _prod_settings(tmp_path)
    app = create_app(s, caller=caller, embedder=HashingEmbedder())

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as c:
            up = await c.post("/auth/signup", json={
                "email": "alice@example.com", "password": "Password123!", "name": "Alice",
            })
            assert up.status_code == 201, up.text

            me0 = (await c.get("/auth/me")).json()
            assert me0["free_calls"] == {"limit": 5, "used": 0, "remaining": 5}

            # Create a user API key: shares the same 5-call limit as the browser console session.
            key_res = await c.post("/v1/keys", json={"name": "sdk"})
            assert key_res.status_code == 201, key_res.text
            api_key = key_res.json()["key"]

            for i in range(1, 5):
                r = await c.post("/v1/chat/completions", json={
                    "model": "neuroroute/auto",
                    "messages": [{"role": "user", "content": f"Question {i}"}],
                })
                assert r.status_code == 200, r.text
                assert r.headers["x-neuroroute-free-limit"] == "5"
                assert r.headers["x-neuroroute-free-used"] == str(i)
                assert r.headers["x-neuroroute-free-remaining"] == str(5 - i)
                assert r.headers["x-neuroroute-byok"] == "false"

            # 5th call via bearer API key shares the same user quota.
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="https://test",
                headers={"Authorization": f"Bearer {api_key}"},
            ) as sdk:
                r5 = await sdk.post("/v1/chat/completions", json={
                    "model": "neuroroute/auto",
                    "messages": [{"role": "user", "content": "Question 5 via SDK"}],
                })
                assert r5.status_code == 200, r5.text
                assert r5.headers["x-neuroroute-free-used"] == "5"
                assert r5.headers["x-neuroroute-free-remaining"] == "0"

                # 6th call without BYOK returns HTTP 402 with byok_required payload.
                r6 = await sdk.post("/v1/chat/completions", json={
                    "model": "neuroroute/auto",
                    "messages": [{"role": "user", "content": "Question 6 blocked"}],
                })
                assert r6.status_code == 402
                detail = r6.json()["detail"]
                assert detail["code"] == "byok_required"
                assert detail["free_calls_limit"] == 5
                assert detail["free_calls_used"] == 5
                assert detail["free_calls_remaining"] == 0

                # Single-provider BYOK (Groq only) bypasses 402, succeeds, and records byok trace.
                r_byok = await sdk.post(
                    "/v1/chat/completions",
                    headers={"X-BYOK-Groq": "user-groq-secret"},
                    json={
                        "model": "neuroroute/auto",
                        "messages": [{"role": "user", "content": "Question 7 with BYOK"}],
                        "neuroroute": {"return_trace": True},
                    },
                )
                assert r_byok.status_code == 200, r_byok.text
                assert r_byok.headers["x-neuroroute-byok"] == "true"
                assert r_byok.json()["neuroroute"]["byok"] == ["groq"]

                # Invalid BYOK key MUST NOT fall back to host credentials -> returns 401.
                r_bad = await sdk.post(
                    "/v1/chat/completions",
                    headers={"X-BYOK-Groq": "bad-user-key"},
                    json={
                        "model": "neuroroute/auto",
                        "messages": [{"role": "user", "content": "Bad BYOK"}],
                    },
                )
                assert r_bad.status_code == 401

                # Streamed BYOK call also succeeds without consuming host calls.
                r_stream = await sdk.post(
                    "/v1/chat/completions",
                    headers={"X-BYOK-Groq": "user-groq-secret"},
                    json={
                        "model": "neuroroute/auto",
                        "stream": True,
                        "messages": [{"role": "user", "content": "Streamed BYOK"}],
                    },
                )
                assert r_stream.status_code == 200
                assert r_stream.headers["x-neuroroute-byok"] == "true"

            # Free count remains capped at 5 (never incremented past 5).
            me_after = (await c.get("/auth/me")).json()
            assert me_after["free_calls"] == {"limit": 5, "used": 5, "remaining": 0}

            # Admin account has unlimited calls (free_calls is None).
            await c.post("/auth/logout")
            adm = await c.post("/auth/login", json={
                "email": "owner@example.com", "password": "OwnerPassword123!",
            })
            assert adm.status_code == 200
            assert (await c.get("/auth/me")).json()["free_calls"] is None
            for i in range(6):
                ra = await c.post("/v1/chat/completions", json={
                    "model": "neuroroute/auto",
                    "messages": [{"role": "user", "content": f"Admin call {i}"}],
                })
                assert ra.status_code == 200

    # Persistence across app restart using the same SQLite DB.
    app2 = create_app(_prod_settings(tmp_path), caller=caller, embedder=HashingEmbedder())
    async with app2.router.lifespan_context(app2):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app2), base_url="https://test") as c2:
            login = await c2.post("/auth/login", json={
                "email": "alice@example.com", "password": "Password123!",
            })
            assert login.status_code == 200
            me_persisted = (await c2.get("/auth/me")).json()
            assert me_persisted["free_calls"] == {"limit": 5, "used": 5, "remaining": 0}


async def test_demo_ip_five_call_limit_and_byok(tmp_path: Path):
    app = create_app(_prod_settings(tmp_path), caller=_OkCaller(), embedder=HashingEmbedder())
    ip1 = {"Authorization": "Bearer nr_demo_public", "X-Vercel-Forwarded-For": "198.51.100.1"}
    ip2 = {"Authorization": "Bearer nr_demo_public", "X-Vercel-Forwarded-For": "198.51.100.2"}

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as c:
            cfg = (await c.get("/v1/public/config", headers={"X-Vercel-Forwarded-For": "198.51.100.1"})).json()
            assert cfg["free_calls_limit"] == 5
            assert cfg["demo_free"] == {"limit": 5, "used": 0, "remaining": 5}

            # 403 forced tier must not consume a free call.
            forbidden = await c.post("/v1/chat/completions", headers=ip1, json={
                "model": "neuroroute/tier/T2",
                "messages": [{"role": "user", "content": "Forced"}],
            })
            assert forbidden.status_code == 403

            for i in range(1, 6):
                r = await c.post("/v1/chat/completions", headers=ip1, json={
                    "model": "neuroroute/auto",
                    "messages": [{"role": "user", "content": f"Demo prompt {i}"}],
                })
                assert r.status_code == 200, r.text
                assert r.headers["x-neuroroute-free-used"] == str(i)
                assert r.headers["x-neuroroute-free-remaining"] == str(5 - i)

            blocked = await c.post("/v1/chat/completions", headers=ip1, json={
                "model": "neuroroute/auto",
                "messages": [{"role": "user", "content": "6th demo prompt"}],
            })
            assert blocked.status_code == 402
            assert blocked.json()["detail"]["code"] == "byok_required"

            # BYOK unblocks visitor 1 immediately.
            unblocked = await c.post(
                "/v1/chat/completions",
                headers={**ip1, "X-BYOK-Nvidia": "user-nvidia-key"},
                json={"model": "neuroroute/auto", "messages": [{"role": "user", "content": "With BYOK"}]},
            )
            assert unblocked.status_code == 200, unblocked.text
            assert unblocked.headers["x-neuroroute-byok"] == "true"

            # Visitor 2 has an independent 5-call allowance.
            r_ip2 = await c.post("/v1/chat/completions", headers=ip2, json={
                "model": "neuroroute/auto",
                "messages": [{"role": "user", "content": "Visitor 2"}],
            })
            assert r_ip2.status_code == 200
            assert r_ip2.headers["x-neuroroute-free-remaining"] == "4"


async def test_pool_byok_never_uses_host_keys_or_quota(tmp_path: Path):
    s = Settings(
        _env_file=None,
        groq_api_key="HOST-GROQ-SECRET",
        gemini_api_key="HOST-GEMINI-SECRET",
        nvidia_api_key="",
        nr_models_file=str(Path(__file__).parent / "models.test.yaml"),
        artifacts_dir=tmp_path / "artifacts",
    )
    reg = Registry.load(s.models_path, s)
    quota = QuotaManager()
    seen_clients: list[tuple[str, str]] = []

    async def inspect_caller(ref, messages, params) -> CallOutput:
        client = pool._client(ref.provider)
        seen_clients.append((ref.provider, client.api_key))
        if client.api_key == "rate-limited-user-key":
            raise ProviderError(429, "user quota exceeded", retry_after=30)
        return CallOutput(text="ok", finish_reason="stop", tokens_in=5, tokens_out=2, headers={})

    pool = ProviderPool(s, reg, quota, caller=inspect_caller)
    res = await pool.complete("T0", [{"role": "user", "content": "hi"}],
                              provider_keys={"nvidia": "USER-NVIDIA-ONLY"})
    assert res.provider == "nvidia"
    assert seen_clients == [("nvidia", "USER-NVIDIA-ONLY")]
    assert quota.snapshot() == []

    # A failing BYOK key never trips the host QuotaManager circuit breaker.
    with pytest.raises(AllProvidersFailed):
        await pool.complete("T0", [{"role": "user", "content": "hi"}],
                            provider_keys={"groq": "rate-limited-user-key"})
    assert quota.snapshot() == []


async def test_verify_byok_endpoint(tmp_path: Path, monkeypatch):
    app = create_app(_prod_settings(tmp_path), caller=_OkCaller(), embedder=HashingEmbedder())

    class _FakeModels:
        def __init__(self, api_key: str):
            self.api_key = api_key

        async def list(self):
            if self.api_key == "good-groq":
                return type("M", (), {"data": [1, 2, 3]})()
            if self.api_key == "bad-gemini":
                req = httpx.Request("GET", "https://gemini.invalid/v1/models")
                resp = httpx.Response(400, request=req)
                raise openai.BadRequestError("Please pass a valid API key", response=resp, body=None)
            raise AssertionError(f"unexpected key {self.api_key}")

    class _FakeCompletions:
        def __init__(self, api_key: str):
            self.api_key = api_key

        async def create(self, **kwargs):
            if self.api_key == "good-nvidia":
                return object()
            req = httpx.Request("POST", "https://nvidia.invalid/v1/chat/completions")
            resp = httpx.Response(401, request=req)
            raise openai.AuthenticationError("Unauthorized", response=resp, body=None)

    class _FakeOpenAI:
        def __init__(self, *, base_url, api_key, **kwargs):
            self.models = _FakeModels(api_key)
            self.chat = type("C", (), {"completions": _FakeCompletions(api_key)})()

        async def close(self):
            return None

    monkeypatch.setattr(openai, "AsyncOpenAI", _FakeOpenAI)

    async with app.router.lifespan_context(app):
        headers = {"Authorization": "Bearer nr_demo_public"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as c:
            empty = await c.post("/v1/byok/verify", headers=headers, json={})
            assert empty.status_code == 400

            mixed = await c.post("/v1/byok/verify", headers=headers, json={
                "groq": "good-groq",
                "gemini": "bad-gemini",
                "nvidia": "good-nvidia",
            })
            assert mixed.status_code == 200, mixed.text
            body = mixed.json()
            assert body["ok"] is False
            assert body["providers"]["groq"]["ok"] is True
            assert body["providers"]["gemini"]["ok"] is False
            assert body["providers"]["nvidia"]["ok"] is True


async def test_deleted_user_id_reuse_does_not_inherit_free_call_count(tmp_path: Path):
    s = _prod_settings(tmp_path)
    app = create_app(s, caller=_OkCaller(), embedder=HashingEmbedder())

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as admin_c:
            # _prod_settings seeds owner@example.com as admin (id=1).
            r_adm = await admin_c.post("/auth/login", json={
                "email": "owner@example.com", "password": "OwnerPassword123!",
            })
            assert r_adm.status_code == 200, r_adm.text

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as c1:
                up1 = await c1.post("/auth/signup", json={
                    "email": "first@example.com", "password": "Password123!", "name": "First",
                })
                assert up1.status_code == 201, up1.text
                first_id = up1.json()["user"]["id"]
                for i in range(5):
                    r = await c1.post("/v1/chat/completions", json={
                        "model": "neuroroute/auto",
                        "messages": [{"role": "user", "content": f"Exhaust {i}"}],
                    })
                    assert r.status_code == 200, r.text
                blocked = await c1.post("/v1/chat/completions", json={
                    "model": "neuroroute/auto",
                    "messages": [{"role": "user", "content": "Over quota"}],
                })
                assert blocked.status_code == 402

            # Delete the exhausted member via admin API.
            deleted = await admin_c.delete(f"/v1/admin/users/{first_id}")
            assert deleted.status_code == 200, deleted.text

            # New signup (even if SQLite reuses first_id) gets a fresh 0/5 free allowance.
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as c2:
                up2 = await c2.post("/auth/signup", json={
                    "email": "second@example.com", "password": "Password123!", "name": "Second",
                })
                assert up2.status_code == 201, up2.text
                me2 = (await c2.get("/auth/me")).json()
                assert me2["free_calls"] == {"limit": 5, "used": 0, "remaining": 5}
                first_ok = await c2.post("/v1/chat/completions", json={
                    "model": "neuroroute/auto",
                    "messages": [{"role": "user", "content": "Fresh call"}],
                })
                assert first_ok.status_code == 200, first_ok.text
                assert first_ok.headers["x-neuroroute-free-used"] == "1"
                assert first_ok.headers["x-neuroroute-free-remaining"] == "4"
