import asyncio
import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import accounts, admin, chat, knowledge, platform
from app.core.auth import ensure_admin
from app.core.config import Settings, get_settings
from app.core.services import attach_memory_persistence, build_services
from app.db.session import init_db

API_PREFIXES = ("v1/", "auth/", "admin/", "docs", "openapi.json", "healthz")


class SinglePageApp(StaticFiles):
    """Static files with a fallback to index.html, so client-side routes such as /app/traces load on a
    hard refresh. Unknown API paths and missing asset files still return 404."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            last = path.rsplit("/", 1)[-1]
            if e.status_code != 404 or path.startswith(API_PREFIXES) or "." in last:
                raise
            return await super().get_response("index.html", scope)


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
        await services.events.start()
        memory_sync = None
        memory_queue = None
        try:
            await init_db(services.engine)
            owner = await ensure_admin(services)
            if owner:
                logging.getLogger(__name__).info("owner account ready: %s", owner)
            restored = await attach_memory_persistence(services)
            if restored:
                logging.getLogger(__name__).info("restored %d learned experience items from the database", restored)
            app.state.services = services
            memory_queue = services.events.subscribe()

            async def sync_memory_updates():
                while True:
                    event = await memory_queue.get()
                    if (event.get("type") == "memory_update" and isinstance(event.get("owner"), int)
                            and event.get("_instance_id") != services.events.instance_id):
                        services.orchestrator.invalidate_tenant_memory(event["owner"])

            memory_sync = asyncio.create_task(sync_memory_updates())
            yield
        finally:
            if memory_sync:
                memory_sync.cancel()
                await asyncio.gather(memory_sync, return_exceptions=True)
            if memory_queue is not None:
                services.events.unsubscribe(memory_queue)
            pending = getattr(services.memory, "_persist_tasks", None)
            if pending:
                await asyncio.gather(*list(pending), return_exceptions=True)
            await services.events.close()
            await services.engine.dispose()

    app = FastAPI(title="NeuroRoute", version="0.1.0", lifespan=lifespan,
                  description="Self-optimizing AI inference gateway (OpenAI-compatible).")
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["x-neuroroute-trace-id"])
    app.include_router(chat.router)
    app.include_router(platform.router)
    app.include_router(accounts.router)
    app.include_router(admin.router)
    app.include_router(knowledge.router)
    @app.get("/ui", include_in_schema=False)
    @app.get("/ui/", include_in_schema=False)
    async def old_console():  # the console moved into the web app
        return RedirectResponse("/app")

    site_dir = settings.site_dir
    if (site_dir / "index.html").exists():
        # The web app (landing pages, sign-in, console). Mounted last, so API routes keep priority.
        app.mount("/", SinglePageApp(directory=site_dir, html=True), name="site")
    else:

        @app.get("/", include_in_schema=False)
        async def root():
            return {"name": "NeuroRoute", "api": "/v1", "docs": "/docs",
                    "web_app": "not built: run `npm install && npm run build` in website/"}
    return app


app = create_app()
