from urllib.parse import parse_qsl, urlencode

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.db.models import Base


def normalize_db_url(url: str) -> tuple[str, dict]:
    """Accept the URLs hosted Postgres providers hand out (Neon, Supabase, Render, Heroku):
    `postgres://` / `postgresql://` → asyncpg driver, and libpq-only query params such as
    `sslmode=require&channel_binding=require` (which asyncpg rejects) → asyncpg's `ssl` argument."""
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    connect_args: dict = {}
    if url.startswith("postgresql+asyncpg://") and "?" in url:
        base, query = url.split("?", 1)
        params = parse_qsl(query, keep_blank_values=True)
        sslmode = next((v for k, v in params if k == "sslmode"), None)
        kept = [(k, v) for k, v in params if k not in ("sslmode", "channel_binding")]
        url = base + ("?" + urlencode(kept) if kept else "")
        if sslmode and sslmode != "disable":
            connect_args["ssl"] = True
    return url, connect_args


def make_engine(url: str) -> AsyncEngine:
    url, connect_args = normalize_db_url(url)
    return create_async_engine(url, pool_pre_ping=True, connect_args=connect_args)


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker:
    return async_sessionmaker(engine, expire_on_commit=False)
