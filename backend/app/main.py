import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request

from app.api import accounts, admin, chat, knowledge, platform
from app.core.auth import ensure_admin
from app.core.config import Settings, get_settings
from app.core.security import RequestSizeLimitMiddleware, SecurityHeadersMiddleware, redact_secrets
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
    """Keep `?api_key=`, Bearer tokens, and provider secrets out of server logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v for k, v in record.args.items()
                }
            else:
                record.args = tuple(redact_secrets(a) if isinstance(a, str) else a for a in record.args)
        return True


_log_mask = _MaskApiKeys()
logging.getLogger("uvicorn.access").addFilter(_log_mask)
logging.getLogger().addFilter(_log_mask)


class CatalystRequestContextMiddleware:
    """Initialize Catalyst's request-scoped SDK and keep its context through background work."""

    def __init__(self, app, settings):
        self.app = app
        self.settings = settings

    async def __call__(self, scope, receive, send):
        if not self.settings.catalyst_storage or scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        from app.db.catalyst import reset_catalyst_app, set_catalyst_app

        token = None
        try:
            try:
                import zcatalyst_sdk

                request = Request(scope, receive=receive)
                catalyst_app = zcatalyst_sdk.initialize(req=request)
                token = set_catalyst_app(catalyst_app)
                app = scope["app"]
                if not app.state.catalyst_storage_ready:
                    async with app.state.catalyst_storage_lock:
                        if not app.state.catalyst_storage_ready:
                            services = app.state.services
                            await services.storage.validate_schema()
                            owner = await ensure_admin(services)
                            if owner:
                                logging.getLogger(__name__).info("owner account ready: %s", owner)
                            documents = await services.storage.list_knowledge_documents()
                            for source, text in documents:
                                await asyncio.to_thread(services.retriever.replace, source, text)
                            if documents:
                                logging.getLogger(__name__).info(
                                    "restored %d persistent knowledge documents from Catalyst Data Store",
                                    len(documents))
                            restored = await attach_memory_persistence(services)
                            if restored:
                                logging.getLogger(__name__).info(
                                    "restored %d learned experience items from Catalyst Data Store", restored)
                            app.state.catalyst_storage_ready = True
            except Exception:
                logging.getLogger(__name__).exception("Catalyst Data Store request initialization failed")
                response = JSONResponse(status_code=503, content={
                    "detail": "Catalyst storage is unavailable. Check AppSail SDK access and the Data Store schema."})
                await response(scope, receive, send)
                return

            # Keep application exceptions inside the normal FastAPI error-handling stack. Only
            # Catalyst context and schema initialization failures should be translated to 503.
            await self.app(scope, receive, send)
        finally:
            if token is not None:
                reset_catalyst_app(token)


def create_app(settings: Settings | None = None, **service_overrides) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        services = build_services(settings, **service_overrides)
        await services.events.start()
        app.state.services = services
        app.state.catalyst_storage_ready = False
        app.state.catalyst_storage_lock = asyncio.Lock()
        memory_sync = None
        memory_queue = None
        try:
            if settings.catalyst_storage:
                logging.getLogger(__name__).info("using persistent Catalyst CloudScale Data Store")
            else:
                await init_db(services.engine)
                owner = await ensure_admin(services)
                if owner:
                    logging.getLogger(__name__).info("owner account ready: %s", owner)
                restored = await attach_memory_persistence(services)
                if restored:
                    logging.getLogger(__name__).info(
                        "restored %d learned experience items from the database", restored)
                app.state.catalyst_storage_ready = True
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
            if services.engine is not None:
                await services.engine.dispose()

    app = FastAPI(title="NeuroRoute", version="0.1.0", lifespan=lifespan,
                  description="Self-optimizing AI inference gateway (OpenAI-compatible).")
    raw_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    cors_allow_origins = [] if (settings.production and raw_origins == ["*"]) else raw_origins

    app.add_middleware(CatalystRequestContextMiddleware, settings=settings)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allow_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Admin-Token",
            "X-BYOK-Groq",
            "X-BYOK-Gemini",
            "X-BYOK-Nvidia",
        ],
        expose_headers=[
            "x-neuroroute-trace-id",
            "x-neuroroute-byok",
            "x-neuroroute-free-limit",
            "x-neuroroute-free-used",
            "x-neuroroute-free-remaining",
        ],
    )
    app.add_middleware(RequestSizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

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
