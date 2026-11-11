from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.main import create_app
from app.routing.embeddings import HashingEmbedder
from tests.fakes import FakeLLM

API_KEY = "nr_test"


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        groq_api_key="x", gemini_api_key="x", nvidia_api_key="x",
        nr_models_file=str(Path(__file__).parent / "models.test.yaml"),
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        dev_api_key=API_KEY, admin_token="admin", nr_enable_web_search=False,
        artifacts_dir=tmp_path / "artifacts",
    )


@pytest.fixture
def fake():
    return FakeLLM()


@pytest.fixture
async def client(settings, fake):
    app = create_app(settings, caller=fake, embedder=HashingEmbedder())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test",
                                     headers={"Authorization": f"Bearer {API_KEY}"}) as c:
            c.app = app
            yield c


async def chat(client, content, model="neuroroute/auto", **extra):
    r = await client.post("/v1/chat/completions",
                          json={"model": model, "messages": [{"role": "user", "content": content}], **extra})
    assert r.status_code == 200, r.text
    return r.json()
