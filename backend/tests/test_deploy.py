"""Deployment behaviour: production lockdown, public demo key limits, hosted-Postgres URLs,
experience memory surviving a restart, per-profile artifacts."""

from contextlib import asynccontextmanager

import httpx
import pytest

from app.core.ratelimit import DemoLimiter
from app.db.session import normalize_db_url
from app.main import create_app
from app.routing.embeddings import HashingEmbedder
from tests.fakes import FakeLLM


@asynccontextmanager
async def make_client(settings, fake=None, key="nr_test"):
    fake = fake or FakeLLM()
    app = create_app(settings, caller=fake, embedder=HashingEmbedder())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test",
                                     headers={"Authorization": f"Bearer {key}"}) as c:
            c.app = app
            yield c


def body(content="Rephrase: thanks for the help", **extra):
    return {"messages": [{"role": "user", "content": content}], **extra}


async def test_production_refuses_default_dev_key_and_admin_token(settings):
    prod = settings.model_copy(update={"nr_env": "production", "dev_api_key": "nr_dev_local",
                                       "admin_token": "change-me", "nr_admin_email": "owner@example.com",
                                       "nr_admin_password": "owner-password-123"})
    async with make_client(prod, key="nr_dev_local") as c:
        assert (await c.post("/v1/chat/completions", json=body())).status_code == 401
        r = await c.post("/admin/keys", json={"name": "x"}, headers={"x-admin-token": "change-me"})
        assert r.status_code == 403 and "ADMIN_TOKEN" in r.text
        assert (await c.get("/healthz")).status_code == 200  # health checks stay open


async def test_production_refuses_custom_dev_key(settings):
    prod = settings.model_copy(update={"nr_env": "production", "dev_api_key": "custom-dev-key",
                                       "nr_admin_email": "owner@example.com",
                                       "nr_admin_password": "owner-password-123"})
    async with make_client(prod, key="custom-dev-key") as c:
        assert (await c.post("/v1/chat/completions", json=body())).status_code == 401


async def test_production_with_real_admin_token_can_issue_keys(settings):
    prod = settings.model_copy(update={"nr_env": "production", "admin_token": "s3cret-admin",
                                       "nr_admin_email": "owner@example.com",
                                       "nr_admin_password": "owner-password-123"})
    async with make_client(prod) as c:
        r = await c.post("/admin/keys", json={"name": "team"}, headers={"x-admin-token": "s3cret-admin"})
        key = r.json()["key"]
        r = await c.post("/v1/chat/completions", json=body(), headers={"Authorization": f"Bearer {key}"})
        assert r.status_code == 200


async def test_signup_defaults_to_closed_in_production_and_open_in_development(settings):
    async with make_client(settings) as c:
        assert (await c.get("/auth/session")).json()["signup_open"] is True

    prod = settings.model_copy(update={"nr_env": "production", "nr_admin_email": "owner@example.com",
                                       "nr_admin_password": "owner-password-123"})
    async with make_client(prod) as c:
        assert (await c.get("/auth/session")).json()["signup_open"] is False
        assert (await c.post("/auth/signup", json={"email": "new@example.com", "password": "long password"})
                ).status_code == 403


async def test_production_requires_an_explicit_or_existing_admin(settings):
    prod = settings.model_copy(update={"nr_env": "production", "nr_allow_signup": True})
    with pytest.raises(RuntimeError, match="NR_ADMIN_EMAIL and NR_ADMIN_PASSWORD"):
        async with make_client(prod):
            pass


async def test_bundled_knowledge_docs_are_dev_only_and_custom_docs_still_load(settings, tmp_path):
    async with make_client(settings) as c:
        assert c.app.state.services.retriever.sources()

    owner = {"nr_env": "production", "nr_admin_email": "owner@example.com",
             "nr_admin_password": "owner-password-123"}
    async with make_client(settings.model_copy(update=owner)) as c:
        assert c.app.state.services.retriever.sources() == []

    docs_dir = tmp_path / "tenant-docs"
    docs_dir.mkdir()
    (docs_dir / "policy.md").write_text("# Tenant policy\nKeep customer data private.")
    async with make_client(settings.model_copy(update={**owner, "docs_dir": docs_dir})) as c:
        sources = c.app.state.services.retriever.sources()
        assert [source["source"] for source in sources] == ["policy.md"]


async def test_public_demo_key_is_rate_limited_and_restricted(settings):
    demo = settings.model_copy(update={"public_demo_key": "nr_demo_public", "demo_rpm_per_ip": 2,
                                       "demo_max_tokens": 64})
    async with make_client(demo, key="nr_demo_public") as c:
        cfg = (await c.get("/v1/public/config")).json()
        assert cfg["demo_key"] == "nr_demo_public" and cfg["demo_limits"]["per_ip_per_minute"] == 2
        assert (await c.post("/v1/chat/completions", json=body(max_tokens=4000))).status_code == 200
        r = await c.post("/v1/chat/completions", json=body(model="neuroroute/tier/T3"))
        assert r.status_code == 403
        r = await c.post("/v1/chat/completions", json=body("Rephrase: bye"))
        assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1
        # read-only dashboard endpoints keep working for the demo key
        assert (await c.get("/v1/stats/summary")).status_code == 200


def test_demo_limiter_daily_cap():
    lim = DemoLimiter(per_ip_per_minute=100, daily_cap=3)
    assert [lim.check(f"10.0.0.{i}") for i in range(3)] == [None, None, None]
    assert lim.check("10.0.0.9") > 0


@pytest.mark.parametrize("url,expected,ssl", [
    ("postgresql://u:p@ep-x.neon.tech/db?sslmode=require&channel_binding=require",
     "postgresql+asyncpg://u:p@ep-x.neon.tech/db", True),
    ("postgres://u:p@host:5432/db", "postgresql+asyncpg://u:p@host:5432/db", False),
    ("postgresql://u:p@host/db?sslmode=disable&application_name=nr",
     "postgresql+asyncpg://u:p@host/db?application_name=nr", False),
    ("sqlite+aiosqlite:///./x.db", "sqlite+aiosqlite:///./x.db", False),
])
def test_hosted_postgres_urls(url, expected, ssl):
    out, args = normalize_db_url(url)
    assert out == expected and bool(args.get("ssl")) is ssl


async def test_learned_experience_survives_restart(settings):
    fake = FakeLLM()
    fake.verifier_scores = {"T1": 0.1, "T2": 0.95}
    async with make_client(settings, fake) as c:
        r = await c.post("/v1/chat/completions", json=body(
            "Compare the trade-offs of two designs", neuroroute={"cache": False, "verify": True}))
        assert r.json()["neuroroute"]["final_tier"] == "T2"
        assert (await c.get("/v1/memory/stats")).json()["memory"]["items"] == 1
    # A fresh process (e.g. a free host restarting the container) gets it back from the database.
    async with make_client(settings) as c:
        stats = (await c.get("/v1/memory/stats")).json()["memory"]
        assert stats["items"] == 1
        assert stats["per_tier"]["T1"]["solve_rate"] == 0.0 and stats["per_tier"]["T2"]["solve_rate"] == 1.0


def test_artifacts_are_per_profile_and_embedder(settings):
    local = settings.model_copy(update={"nr_models_file": "models.local.yaml"})
    cloud = settings.model_copy(update={"nr_models_file": "models.yaml"})
    assert local.profile == "local" and cloud.profile == "cloud"
    mem, conf = cloud.artifact_paths("fastembed/bge-small-en-v1.5")
    assert mem.name == "experience-cloud-fastembed_bge_small_en_v1_5.npz"
    assert conf.name == "confidence-cloud.json"
    assert local.artifact_paths("ollama/nomic-embed-text")[0].name == "experience-local-ollama_nomic_embed_text.npz"


async def test_demo_feedback_is_recorded_but_never_trains_the_router(settings):
    demo = settings.model_copy(update={"public_demo_key": "nr_demo_public", "demo_rpm_per_ip": 50})
    async with make_client(demo, key="nr_demo_public") as c:
        r = await c.post("/v1/chat/completions", json=body(neuroroute={"cache": False}))
        tid = r.json()["neuroroute"]["trace_id"]
        r = await c.post("/v1/feedback", json={"trace_id": tid, "correct": False})
        assert r.status_code == 200 and r.json()["memory_updated"] is False
        assert c.app.state.services.memory.stats()["items"] == 0


async def test_feedback_sent_before_the_trace_is_stored_still_lands(settings, monkeypatch):
    import asyncio

    from app.api import chat as chat_api

    real = chat_api._persist

    async def slow_persist(*args):  # the trace write lands 0.3 s after the response
        await asyncio.sleep(0.3)
        await real(*args)

    pending = []

    async def schedule(*args):  # returns at once, like a real server finishing the response first
        pending.append(asyncio.get_running_loop().create_task(slow_persist(*args)))

    monkeypatch.setattr(chat_api, "_persist", schedule)
    async with make_client(settings) as c:
        r = await c.post("/v1/chat/completions", json=body(neuroroute={"cache": False}))
        tid = r.json()["neuroroute"]["trace_id"]
        r = await c.post("/v1/feedback", json={"trace_id": tid, "correct": True})
        assert r.status_code == 200 and r.json()["memory_updated"] is True
        await asyncio.gather(*pending)


async def test_web_app_is_served_with_client_side_route_fallback(settings, tmp_path):
    site = tmp_path / "site"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text("<title>NeuroRoute app</title>")
    (site / "assets" / "app.js").write_text("console.log(1)")
    async with make_client(settings.model_copy(update={"site_dir": site})) as c:
        for route in ("/", "/app/traces", "/login"):  # client-side routes load the app on a hard refresh
            assert "NeuroRoute app" in (await c.get(route)).text
        assert (await c.get("/assets/app.js")).status_code == 200
        assert (await c.get("/assets/missing.js")).status_code == 404
        assert (await c.get("/v1/nope")).status_code == 404  # unknown API paths are not swallowed
        assert (await c.get("/healthz")).status_code == 200
        assert (await c.get("/v1/models")).status_code == 200
        r = await c.get("/ui/", follow_redirects=False)
        assert r.status_code in (302, 307) and r.headers["location"] == "/app"


async def test_root_explains_when_the_web_app_is_not_built(settings, tmp_path):
    async with make_client(settings.model_copy(update={"site_dir": tmp_path / "missing"})) as c:
        assert "not built" in (await c.get("/")).json()["web_app"]
