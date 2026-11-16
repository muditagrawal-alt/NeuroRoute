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


# Columns added after the first release. create_all() never alters an existing table, so databases created
# by an older version get these added on startup (both SQLite and Postgres accept this form).
_ADDED_COLUMNS = {"api_keys": {"user_id": "INTEGER", "last_used_at": "TIMESTAMP"},
                  "users": {"disabled": "BOOLEAN NOT NULL DEFAULT FALSE"}}


def _add_missing_columns(conn) -> None:
    from sqlalchemy import inspect, text

    insp = inspect(conn)
    for table, cols in _ADDED_COLUMNS.items():
        have = {c["name"] for c in insp.get_columns(table)}
        for name, ddl in cols.items():
            if name not in have:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker:
    return async_sessionmaker(engine, expire_on_commit=False)
