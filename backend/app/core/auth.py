"""Who is calling: an API key (Bearer), the public demo key, or a signed-in console session (cookie).

`require_api_key` returns the id of the API key the request is billed to and puts a `Principal` on
`request.state`. Console sessions act through the account's own "Console" key, so every trace has an owner.
What a caller may *see* is decided by `trace_scope`: admins and the local dev key see everything, an account
sees the traffic of its own keys, the demo key sees demo traffic, and a bare key sees only itself.
"""

import asyncio
import hashlib
import hmac
import logging
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import delete, select

from app.core.config import DEFAULT_ADMIN_TOKEN
from app.core.passwords import hash_password, verify_password
from app.core.security import resolve_ips
from app.db.catalyst import CatalystStore
from app.db.models import ApiKey, SessionRow, User

DEMO_KEY_ID = -1  # api_key_id recorded on traces made with the public demo key
SESSION_COOKIE = "nr_session"
CONSOLE_KEY_NAME = "Console"
_last_used_written: dict[int, float] = {}  # key id → monotonic time of the last last_used_at write


@dataclass
class Principal:
    kind: str  # dev | demo | key | session
    key_id: int | None = None
    user: User | None = None

    @property
    def is_admin(self) -> bool:
        return self.kind == "dev" or (self.user is not None and self.user.role == "admin")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> str:
    return "nr_live_" + secrets.token_urlsafe(24)


async def create_api_key(s, name: str, user_id: int | None) -> tuple[ApiKey, str]:
    key = new_key()
    row = ApiKey(name=name, key_hash=hash_key(key), prefix=key[:12], user_id=user_id)
    if isinstance(s, CatalystStore):
        await s.create_api_key(row)
        return row, key
    s.add(row)
    await s.flush()
    return row, key


async def console_key_id(s, user: User) -> int:
    """The key that console (session) requests are recorded under; created on first use."""
    if isinstance(s, CatalystStore):
        row = await s.find_console_key(user.id, CONSOLE_KEY_NAME)
        if row is None:
            row, _ = await create_api_key(s, CONSOLE_KEY_NAME, user.id)
        return row.id
    row = (await s.execute(select(ApiKey).where(
        ApiKey.user_id == user.id, ApiKey.name == CONSOLE_KEY_NAME, ApiKey.revoked.is_(False))
        .order_by(ApiKey.id).limit(1))).scalar_one_or_none()
    if row is None:
        row, _ = await create_api_key(s, CONSOLE_KEY_NAME, user.id)
        await s.commit()
    return row.id


async def create_session(s, user: User, days: int) -> str:
    token = secrets.token_urlsafe(32)
    session = SessionRow(token_hash=hash_key(token), user_id=user.id,
                         expires_at=datetime.now(UTC) + timedelta(days=days))
    if isinstance(s, CatalystStore):
        await s.add_session(session)
    else:
        s.add(session)
    return token


async def session_user(s, token: str) -> User | None:
    if isinstance(s, CatalystStore):
        row = await s.find_session(hash_key(token))
        if row is None:
            return None
        expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
        if expires < datetime.now(UTC):
            await s.delete_session(row.token_hash)
            return None
        user = await s.get_user(row.user_id)
        return None if user is None or user.disabled else user
    row = (await s.execute(select(SessionRow).where(SessionRow.token_hash == hash_key(token)))).scalar_one_or_none()
    if row is None:
        return None
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
    if expires < datetime.now(UTC):
        await s.delete(row)
        await s.commit()
        return None
    user = await s.get(User, row.user_id)
    return None if user is None or user.disabled else user


async def require_api_key(request: Request, authorization: str = Header(default="")) -> int | None:
    """Returns the api_keys.id the request runs under (None for the dev key). Raises 401 otherwise.
    GET requests may pass the key as `?api_key=` because browsers' EventSource can't set headers."""
    token = authorization.removeprefix("Bearer ").strip()
    if not token and request.method == "GET":
        token = request.query_params.get("api_key", "").strip()
    services = request.app.state.services
    settings = services.settings
    if not token:
        cookie = request.cookies.get(SESSION_COOKIE)
        if cookie:
            if services.storage is not None:
                user = await session_user(services.storage, cookie)
                if user is not None:
                    key_id = await console_key_id(services.storage, user)
                    request.state.principal = Principal("session", key_id, user)
                    return key_id
            else:
                async with services.sessionmaker() as s:
                    user = await session_user(s, cookie)
                    if user is not None:
                        key_id = await console_key_id(s, user)
                        request.state.principal = Principal("session", key_id, user)
                        return key_id
        raise HTTPException(401, "sign in or send a bearer API key")
    dev = settings.dev_api_key
    # The development key grants owner-level visibility. Never accept it in production,
    # even when an operator changes its value from the well-known local default.
    dev_allowed = bool(dev) and not settings.production
    if dev_allowed and hmac.compare_digest(token, dev):
        request.state.principal = Principal("dev")
        return None
    demo = settings.public_demo_key
    if demo and hmac.compare_digest(token, demo):
        request.state.demo = True
        request.state.principal = Principal("demo", DEMO_KEY_ID)
        return DEMO_KEY_ID
    if services.storage is not None:
        row = await services.storage.find_api_key_by_hash(hash_key(token))
        if row is None or row.revoked:
            raise HTTPException(401, "invalid API key")
        user = await services.storage.get_user(row.user_id) if row.user_id else None
        if user is not None and user.disabled:
            raise HTTPException(403, "this account is suspended")
        now = time.monotonic()
        if now - _last_used_written.get(row.id, -1e9) > 60:
            _last_used_written[row.id] = now
            row.last_used_at = datetime.now(UTC)
            await services.storage.update_api_key(row)
    else:
        async with services.sessionmaker() as s:
            row = (await s.execute(select(ApiKey).where(ApiKey.key_hash == hash_key(token),
                                                        ApiKey.revoked.is_(False)))).scalar_one_or_none()
            if row is None:
                raise HTTPException(401, "invalid API key")
            user = await s.get(User, row.user_id) if row.user_id else None
            if user is not None and user.disabled:
                raise HTTPException(403, "this account is suspended")
            now = time.monotonic()
            if now - _last_used_written.get(row.id, -1e9) > 60:  # at most one write a minute per key
                _last_used_written[row.id] = now
                row.last_used_at = datetime.now(UTC)
                await s.commit()
    request.state.principal = Principal("key", row.id, user)
    return row.id


async def trace_scope(request: Request) -> set[int] | None:
    """API-key ids whose traffic the caller may see; None means everything."""
    p: Principal | None = getattr(request.state, "principal", None)
    if p is None:
        return set()
    if p.is_admin:
        return None
    if p.user is not None:
        services = request.app.state.services
        if services.storage is not None:
            return await services.storage.key_ids_of(p.user.id)
        async with services.sessionmaker() as s:
            ids = (await s.execute(select(ApiKey.id).where(ApiKey.user_id == p.user.id))).scalars().all()
        return set(ids)
    return {p.key_id} if p.key_id is not None else set()


async def require_user(request: Request) -> User:
    """Console-only endpoints (account, key management): a signed-in session is required."""
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        services = request.app.state.services
        if services.storage is not None:
            user = await session_user(services.storage, cookie)
        else:
            async with services.sessionmaker() as s:
                user = await session_user(s, cookie)
        if user is not None:
            return user
    raise HTTPException(401, "sign in required")


async def require_admin_user(request: Request) -> User:
    """Console admin pages: a signed-in session whose account has the admin role."""
    user = await require_user(request)
    if user.role != "admin":
        raise HTTPException(403, "admins only")
    return user


async def _require_production_admin(services, message: str) -> None:
    if not services.settings.production:
        return
    if services.storage is not None:
        active = any(user.role == "admin" and not user.disabled for user in await services.storage.list_users())
        if not active:
            raise RuntimeError(message)
        return
    async with services.sessionmaker() as s:
        active_admin = (await s.execute(select(User.id).where(
            User.role == "admin", User.disabled.is_(False)).limit(1))).scalar_one_or_none()
    if active_admin is None:
        raise RuntimeError(message)


async def ensure_admin(services) -> str | None:
    """Create the owner account from NR_ADMIN_EMAIL / NR_ADMIN_PASSWORD, or bring an existing account with
    that email in line (admin role, not suspended, this password). Returns the email when one is configured."""
    settings = services.settings
    email, password = settings.nr_admin_email.strip().lower(), settings.nr_admin_password
    if not email or not password:
        await _require_production_admin(
            services,
            "Production requires NR_ADMIN_EMAIL and NR_ADMIN_PASSWORD, or an existing active admin account",
        )
        return None
    if len(password) < 8:
        logging.getLogger(__name__).warning("NR_ADMIN_PASSWORD is shorter than 8 characters; owner account not created")
        await _require_production_admin(
            services,
            "Production requires NR_ADMIN_PASSWORD to be at least 8 characters, or an existing active admin",
        )
        return None
    if services.storage is not None:
        storage = services.storage
        user = await storage.get_user_by_email(email)
        if user is None:
            user = User(email=email, name=email.split("@")[0], role="admin",
                        password_hash=await asyncio.to_thread(hash_password, password), disabled=False)
            await storage.create_user(user)
            await create_api_key(storage, CONSOLE_KEY_NAME, user.id)
        else:
            user.role, user.disabled = "admin", False
            if not await asyncio.to_thread(verify_password, password, user.password_hash):
                user.password_hash = await asyncio.to_thread(hash_password, password)
                await storage.delete_sessions_for_user(user.id)
            await storage.update_user(user)
    else:
        async with services.sessionmaker() as s:
            user = (await s.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if user is None:
                user = User(email=email, name=email.split("@")[0], role="admin",
                            password_hash=await asyncio.to_thread(hash_password, password))
                s.add(user)
                await s.flush()
                await create_api_key(s, CONSOLE_KEY_NAME, user.id)
            else:
                user.role, user.disabled = "admin", False
                if not await asyncio.to_thread(verify_password, password, user.password_hash):
                    user.password_hash = await asyncio.to_thread(hash_password, password)
                    # Changing the owner password also invalidates sessions made with the old password.
                    await s.execute(delete(SessionRow).where(SessionRow.user_id == user.id))
            await s.commit()
    return email


async def require_admin(request: Request, x_admin_token: str = Header(default="")) -> None:
    settings = request.app.state.services.settings
    expected = settings.admin_token
    weak = expected in ("", DEFAULT_ADMIN_TOKEN, "admin", "secret", "password", "12345678") or len(expected) < 12
    if settings.production and weak:
        raise HTTPException(403, "admin endpoints are disabled until a strong ADMIN_TOKEN is set")
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(403, "admin token required")


async def require_non_demo_api_key(request: Request, key_id: int | None = Depends(require_api_key)) -> int | None:
    """Block the anonymous public demo key from private telemetry, knowledge, and replay routes."""
    if getattr(request.state, "demo", False):
        raise HTTPException(403, "sign in or use a personal API key to access this endpoint")
    return key_id


ApiKeyDep = Depends(require_api_key)
NonDemoDep = Depends(require_non_demo_api_key)
UserDep = Depends(require_user)
AdminUserDep = Depends(require_admin_user)
AdminDep = Depends(require_admin)

BYOK_HEADERS: dict[str, str] = {
    "groq": "x-byok-groq",
    "gemini": "x-byok-gemini",
    "nvidia": "x-byok-nvidia",
}


def validate_byok_value(provider: str, raw: str) -> str:
    """Reject malformed or header-injection (CRLF/control-char) BYOK API keys."""
    val = raw.strip()
    if not val:
        return ""
    if len(val) > 256 or any(ord(ch) < 33 or ord(ch) == 127 for ch in val):
        raise HTTPException(400, f"invalid {provider} API key format")
    return val


def extract_byok_keys(request: Request) -> dict[str, str]:
    """Read optional user-supplied provider API keys from request headers (never persisted)."""
    keys: dict[str, str] = {}
    for provider, header in BYOK_HEADERS.items():
        val = validate_byok_value(provider, request.headers.get(header) or "")
        if val:
            keys[provider] = val
    return keys


def request_ips(request: Request) -> tuple[str, str]:
    """Return `(client_ip, raw_peer_ip)` via trusted proxy validation."""
    services = getattr(request.app.state, "services", None)
    settings = getattr(services, "settings", None)
    return resolve_ips(request, settings)


def client_ip(request: Request) -> str:
    """Resolve verified client IP behind Vercel proxy -> Caddy -> Uvicorn."""
    return request_ips(request)[0]


def peer_ip(request: Request) -> str:
    """Resolve the direct unspoofable peer IP used to prevent header-rotation abuse."""
    return request_ips(request)[1]
