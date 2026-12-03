"""Builds and holds the long-lived components (one instance per app)."""

import asyncio
import logging
from dataclasses import dataclass, field

from app.cache.semantic_cache import AnswerCache
from app.core.config import DEFAULT_ADMIN_TOKEN, Settings
from app.core.ratelimit import DemoLimiter, FreeCallTracker, KeyedLimiter
from app.db.session import make_engine, make_sessionmaker
from app.execution.confidence import ConfidenceModel
from app.execution.orchestrator import Orchestrator
from app.execution.tools.retrieve import Retriever
from app.providers.pool import Caller, ProviderPool
from app.providers.pricing import Pricing
from app.providers.quota import QuotaManager
from app.providers.registry import Registry
from app.routing.embeddings import build_embedder
from app.routing.estimator import MemoryEstimator, load_estimator
from app.routing.memory import ExperienceMemory
from app.telemetry.events import EventBus

log = logging.getLogger(__name__)


@dataclass
class Services:
    settings: Settings
    registry: Registry
    quota: QuotaManager
    pool: ProviderPool
    pricing: Pricing
    retriever: Retriever
    orchestrator: Orchestrator
    events: EventBus
    engine: object
    sessionmaker: object
    storage: object | None = None
    memory: ExperienceMemory | None = None
    cache: AnswerCache | None = None
    demo_limiter: DemoLimiter | None = None
    user_limiter: KeyedLimiter | None = None  # per-account request limits
    auth_limiter: KeyedLimiter | None = None  # sign-in / sign-up attempts per IP
    free_calls: FreeCallTracker | None = None  # 5-call hosted cap before BYOK
    peer_limiter: KeyedLimiter | None = None  # unspoofable raw-peer backstop against header rotation
    byok_verify_limiter: KeyedLimiter | None = None  # throttle outbound BYOK provider probes
    inference_sem: asyncio.Semaphore | None = None  # cap simultaneous LLM executions under traffic spikes
    max_sse_connections: int = 200
    active_sse_connections: int = field(default=0, init=False)

    @property
    def persistence(self):
        """The active persistent backend passed to repository functions."""
        return self.storage if self.storage is not None else self.sessionmaker


def build_services(settings: Settings, caller: Caller | None = None, embedder=None) -> Services:
    registry = Registry.load(settings.models_path, settings)
    if not registry.enabled:
        log.warning("no provider API keys found — set GROQ_API_KEY etc. in .env")
    quota = QuotaManager()
    pool = ProviderPool(settings, registry, quota, caller=caller)
    pricing = Pricing.load(settings.config_dir / "pricing.yaml")
    embedder = embedder or build_embedder(settings.nr_embedder, settings.ollama_base_url)
    retriever = Retriever(embedder)
    if settings.docs_dir.exists() and settings.should_index_docs:
        n = retriever.index_dir(settings.docs_dir)
        log.info("indexed %d doc chunks from %s with %s", n, settings.docs_dir, embedder.name)
    memory_path, confidence_path = settings.artifact_paths(embedder.name)
    memory = None
    if settings.nr_memory_enabled:
        memory = ExperienceMemory.load(memory_path, embedder.dim, embedder.name)
        log.info("experience memory (%s profile): %d seed items from %s", settings.profile, len(memory),
                 memory_path.name)
    estimator = load_estimator(settings.artifacts_dir, memory)
    confidence_model = ConfidenceModel.load(confidence_path)
    if confidence_model:
        log.info("calibrated confidence model loaded from %s", confidence_path.name)
    cache = AnswerCache() if settings.nr_cache_enabled else None
    events = EventBus(redis_url=settings.nr_redis_url)
    orchestrator = Orchestrator(settings, registry, pool, pricing, embedder, retriever, estimator,
                                memory=memory, cache=cache, confidence_model=confidence_model, events=events)
    storage = None
    if settings.catalyst_storage:
        from app.db.catalyst import CatalystStore

        engine, sessionmaker = None, None
        storage = CatalystStore()
    else:
        engine = make_engine(settings.database_url)
        sessionmaker = make_sessionmaker(engine)
    demo = (DemoLimiter(settings.demo_rpm_per_ip, settings.demo_daily_cap, free_per_ip=settings.free_calls_limit)
            if settings.public_demo_key else None)
    if settings.production:
        if settings.dev_api_key:
            log.info("production: development API key authentication is disabled")
        if settings.admin_token == DEFAULT_ADMIN_TOKEN or len(settings.admin_token) < 12:
            log.warning("production: strong ADMIN_TOKEN is not set, so admin endpoints are disabled")
    return Services(settings, registry, quota, pool, pricing, retriever, orchestrator, events,
                    engine, sessionmaker, storage, memory, cache, demo,
                    KeyedLimiter(settings.user_rpm, settings.user_daily_cap),
                    KeyedLimiter(10, window_s=300),
                    FreeCallTracker(settings.free_calls_limit),
                    KeyedLimiter(max(settings.demo_rpm_per_ip * 5, 30), max(settings.demo_daily_cap, 300)),
                    KeyedLimiter(10, per_day=120, window_s=60),
                    asyncio.Semaphore(max(1, settings.nr_max_concurrent_inference)),
                    max(1, settings.nr_max_sse_connections))


async def attach_memory_persistence(services: Services) -> int:
    """Merge experience learned online (DB) into the seed memory, then persist new outcomes as they
    arrive. Returns the number of rows restored."""
    memory = services.memory
    if memory is None:
        return 0
    import asyncio

    import numpy as np

    from app.db import repo

    profile, embedder = services.settings.profile, memory.embedder_name
    rows = await repo.load_experience(services.persistence, profile, embedder)
    # Old installs wrote every tenant's online labels into this shared profile. Keep only
    # benchmark seed rows as a common prior; new online outcomes use per-key profiles below.
    seed_rows = [r for r in rows if r.source == "benchmark"]
    for r in seed_rows:
        memory.add(np.frombuffer(r.vector, dtype=np.float32), r.labels, r.source, key=r.key)
    tasks: set = set()

    def persist(key, vec, outcomes, source):
        if key is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        t = loop.create_task(repo.upsert_experience(
            services.persistence, profile, embedder, key, np.asarray(vec, dtype=np.float32).tobytes(),
            outcomes, source))
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    def scoped_persist(scoped_profile, scope):
        def save(key, vec, outcomes, source):
            if key is None:
                return
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                return
            async def write_and_notify():
                await repo.upsert_experience(
                    services.persistence, scoped_profile, embedder, key,
                    np.asarray(vec, dtype=np.float32).tobytes(), outcomes, source)
                services.events.publish({"type": "memory_update", "owner": scope})

            t = loop.create_task(write_and_notify())
            tasks.add(t)
            t.add_done_callback(tasks.discard)
        return save

    async def tenant_estimator(scope: int):
        scoped_profile = f"{profile}-k{scope}"
        memory_for_key = ExperienceMemory(memory.dim, embedder, path=None, max_items=memory.max_items)
        rows_for_key = await repo.load_experience(services.persistence, scoped_profile, embedder)
        for row in rows_for_key:
            memory_for_key.add(np.frombuffer(row.vector, dtype=np.float32), row.labels,
                               row.source, key=row.key)
        memory_for_key.on_add = scoped_persist(scoped_profile, scope)
        services.orchestrator.tenant_memories[scope] = memory_for_key
        return MemoryEstimator(memory_for_key, fallback=services.orchestrator.estimator)

    memory.on_add = persist
    memory._persist_tasks = tasks  # keep references so pending writes aren't garbage-collected
    services.orchestrator.tenant_estimator_loader = tenant_estimator
    return len(seed_rows)
