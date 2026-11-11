import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import chat, platform
from app.core.config import Settings, get_settings
from app.core.services import attach_memory_persistence, build_services
from app.db.session import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _MaskApiKeys(logging.Filter):
    """The dashboard's live-event stream passes its key as `?api_key=` (EventSource can't set headers);
    keep keys out of access logs."""

    _pat = re.compile(r"(api_key=)[^&\s\"]+")

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args:
            record.args = tuple(self._pat.sub(r"\1***", a) if isinstance(a, str) else a for a in record.args)
        return True


logging.getLogger("uvicorn.access").addFilter(_MaskApiKeys())


def create_app(settings: Settings | None = None, **service_overrides) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        services = build_services(settings, **service_overrides)
        await init_db(services.engine)
        restored = await attach_memory_persistence(services)
        if restored:
            logging.getLogger(__name__).info("restored %d learned experience items from the database", restored)
        app.state.services = services
        yield
        pending = getattr(services.memory, "_persist_tasks", None)
        if pending:
            import asyncio

            await asyncio.gather(*list(pending), return_exceptions=True)
        await services.engine.dispose()

    app = FastAPI(title="NeuroRoute", version="0.1.0", lifespan=lifespan,
                  description="Self-optimizing AI inference gateway (OpenAI-compatible).")
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["x-neuroroute-trace-id"])
    app.include_router(chat.router)
    app.include_router(platform.router)
    ui_dir = Path(__file__).parent / "ui"
    if ui_dir.exists():
        app.mount("/ui", StaticFiles(directory=ui_dir, html=True), name="ui")
    site_dir = settings.site_dir
    if (site_dir / "index.html").exists():
        # Landing page at "/" (mounted last, so /v1, /admin, /ui, /docs and /healthz keep priority).
        app.mount("/", StaticFiles(directory=site_dir, html=True), name="site")
    elif ui_dir.exists():

        @app.get("/", include_in_schema=False)
        async def root():
            return RedirectResponse("/ui/")
    return app


app = create_app()
