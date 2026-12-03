"""Accounts for the console: sign up, sign in, sign out, and self-service API keys."""

import asyncio
import hashlib
import re
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.core.auth import (
    CONSOLE_KEY_NAME,
    SESSION_COOKIE,
    UserDep,
    console_key_id,
    create_api_key,
    create_session,
    hash_key,
    request_ips,
    session_user,
)
from app.core.passwords import hash_password, verify_password
from app.core.security import is_trusted_proxy
from app.db.models import ApiKey, SessionRow, User
from app.db.repo import get_setting, iso_utc

router = APIRouter()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_KEYS = 20


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(default="", max_length=80)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class KeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


async def signup_open(services) -> bool:
    """The admin's switch in the console wins over the NR_ALLOW_SIGNUP default."""
    return bool(await get_setting(services.persistence, "signup_open", services.settings.signup_open_by_default))


def _user_dict(u: User) -> dict:
    # `avatar` is the SHA-256 of the address, which is what Gravatar looks pictures up by; the console never
    # sends the address itself anywhere.
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "disabled": bool(u.disabled),
            "avatar": hashlib.sha256(u.email.strip().lower().encode()).hexdigest(),
            "created_at": iso_utc(u.created_at)}


def _key_dict(k: ApiKey) -> dict:
    return {"id": k.id, "name": k.name, "prefix": k.prefix, "created_at": iso_utc(k.created_at),
            "last_used_at": iso_utc(k.last_used_at), "revoked": k.revoked}


def _set_cookie(request: Request, response: Response, token: str) -> None:
    settings = request.app.state.services.settings
    # Secure only over HTTPS (uvicorn's --proxy-headers reports the scheme the visitor used), so a container
    # opened at http://localhost still gets a working session in every browser.
    response.set_cookie(SESSION_COOKIE, token, max_age=settings.session_days * 86_400, httponly=True,
                        samesite="lax", secure=request.url.scheme == "https", path="/")


def _throttle(request: Request, what: str) -> None:
    services = request.app.state.services
    ip, raw_peer = request_ips(request)
    wait = services.auth_limiter.check(f"{what}:{ip}")
    if wait is not None:
        raise HTTPException(429, "too many attempts; try again in a few minutes",
                            headers={"Retry-After": str(int(wait) + 1)})
    if raw_peer != ip and not is_trusted_proxy(raw_peer, services.settings.forwarded_allow_ips):
        if services.peer_limiter and (p_wait := services.peer_limiter.check(f"{what}:peer:{raw_peer}")) is not None:
            raise HTTPException(429, "too many attempts; try again in a few minutes",
                                headers={"Retry-After": str(int(p_wait) + 1)})


@router.post("/auth/signup", status_code=201)
async def signup(body: SignupRequest, request: Request, response: Response):
    services = request.app.state.services
    if not await signup_open(services):
        raise HTTPException(403, "sign-up is disabled on this deployment")
    _throttle(request, "signup")
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "enter a valid email address")
    password_hash = await asyncio.to_thread(hash_password, body.password)
    if services.storage is not None:
        storage = services.storage
        if await storage.get_user_by_email(email) is not None:
            raise HTTPException(409, "an account with this email already exists")
        first = await storage.count_users() == 0
        user = User(email=email, name=body.name.strip() or email.split("@")[0], password_hash=password_hash,
                    role="admin" if first else "member", disabled=False)
        try:
            await storage.create_user(user)
            await create_api_key(storage, CONSOLE_KEY_NAME, user.id)
            token = await create_session(storage, user, services.settings.session_days)
        except Exception:
            # Catalyst Data Store does not support multi-table transactions. Remove partial signup rows.
            if user.id:
                await storage.delete_keys_for_user(user.id)
                await storage.delete_user(user.id)
            if await storage.get_user_by_email(email) is not None:
                raise HTTPException(409, "an account with this email already exists") from None
            raise
    else:
        async with services.sessionmaker() as s:
            if (await s.execute(select(User.id).where(User.email == email))).scalar_one_or_none() is not None:
                raise HTTPException(409, "an account with this email already exists")
            first = (await s.execute(select(func.count(User.id)))).scalar_one() == 0
            user = User(email=email, name=body.name.strip() or email.split("@")[0], password_hash=password_hash,
                        role="admin" if first else "member")
            s.add(user)
            try:
                await s.flush()
            except IntegrityError:  # two sign-ups with the same email at the same moment
                raise HTTPException(409, "an account with this email already exists") from None
            await create_api_key(s, CONSOLE_KEY_NAME, user.id)
            token = await create_session(s, user, services.settings.session_days)
            await s.commit()
    # SQLite can reassign a deleted user's primary key; ensure fresh accounts never inherit stale counters.
    if services.free_calls is not None:
        await services.free_calls.reset(services.persistence, user.id)
    _set_cookie(request, response, token)
    return {"user": _user_dict(user)}


@router.post("/auth/login")
async def login(body: LoginRequest, request: Request, response: Response):
    services = request.app.state.services
    _throttle(request, "login")
    email = body.email.strip().lower()
    if services.storage is not None:
        storage = services.storage
        user = await storage.get_user_by_email(email)
        ok = await asyncio.to_thread(verify_password, body.password, user.password_hash if user else None)
        if not ok or user is None:
            raise HTTPException(401, "wrong email or password")
        if user.disabled:
            raise HTTPException(403, "this account is suspended; contact the administrator")
        await storage.delete_expired_sessions()
        token = await create_session(storage, user, services.settings.session_days)
    else:
        async with services.sessionmaker() as s:
            user = (await s.execute(select(User).where(User.email == email))).scalar_one_or_none()
            ok = await asyncio.to_thread(verify_password, body.password, user.password_hash if user else None)
            if not ok or user is None:
                raise HTTPException(401, "wrong email or password")
            if user.disabled:
                raise HTTPException(403, "this account is suspended; contact the administrator")
            await s.execute(delete(SessionRow).where(SessionRow.expires_at < datetime.now(UTC)))
            token = await create_session(s, user, services.settings.session_days)
            await s.commit()
    _set_cookie(request, response, token)
    return {"user": _user_dict(user)}


@router.post("/auth/logout")
async def logout(request: Request, response: Response):
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        services = request.app.state.services
        if services.storage is not None:
            await services.storage.delete_session(hash_key(cookie))
        else:
            async with services.sessionmaker() as s:
                await s.execute(delete(SessionRow).where(SessionRow.token_hash == hash_key(cookie)))
                await s.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.headers["Clear-Site-Data"] = '"cookies", "cache"'
    return {"ok": True}


@router.get("/auth/session")
async def session(request: Request):
    """For the web app's first load: who is signed in, or `user: null` (never an error)."""
    cookie = request.cookies.get(SESSION_COOKIE)
    user = None
    if cookie:
        services = request.app.state.services
        if services.storage is not None:
            user = await session_user(services.storage, cookie)
        else:
            async with services.sessionmaker() as s:
                user = await session_user(s, cookie)
    services = request.app.state.services
    return {"user": _user_dict(user) if user else None, "profile": services.settings.profile,
            "signup_open": await signup_open(services)}


@router.get("/auth/me")
async def me(request: Request, user: User = UserDep):
    services = request.app.state.services
    s = services.settings
    free = (None if user.role == "admin" or not services.free_calls
            else await services.free_calls.status(services.persistence, user.id))
    return {"user": _user_dict(user), "profile": s.profile,
            "limits": {"per_minute": s.user_rpm, "per_day": s.user_daily_cap},
            "free_calls": free}


@router.get("/v1/keys")
async def list_keys(request: Request, user: User = UserDep):
    services = request.app.state.services
    if services.storage is not None:
        await console_key_id(services.storage, user)
        rows = await services.storage.list_api_keys(user.id, active_only=True)
    else:
        async with services.sessionmaker() as s:
            await console_key_id(s, user)
            rows = (await s.execute(select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.revoked.is_(False))
                                    .order_by(ApiKey.id))).scalars().all()
    return {"data": [_key_dict(k) for k in rows]}


@router.post("/v1/keys", status_code=201)
async def create_key(body: KeyRequest, request: Request, user: User = UserDep):
    name = body.name.strip()
    if not name or name == CONSOLE_KEY_NAME:
        raise HTTPException(422, "choose a different name")
    services = request.app.state.services
    if services.auth_limiter and (wait := services.auth_limiter.check(f"keycreate:{user.id}")) is not None:
        raise HTTPException(429, "too many key creation requests; try again shortly",
                            headers={"Retry-After": str(int(wait) + 1)})
    if services.storage is not None:
        n = await services.storage.count_active_keys(user.id)
        if n >= MAX_KEYS:
            raise HTTPException(409, f"limit of {MAX_KEYS} active keys reached; revoke one first")
        row, key = await create_api_key(services.storage, name, user.id)
    else:
        async with services.sessionmaker() as s:
            n = (await s.execute(select(func.count(ApiKey.id)).where(
                ApiKey.user_id == user.id, ApiKey.revoked.is_(False)))).scalar_one()
            if n >= MAX_KEYS:
                raise HTTPException(409, f"limit of {MAX_KEYS} active keys reached; revoke one first")
            row, key = await create_api_key(s, name, user.id)
            await s.commit()
    return {**_key_dict(row), "key": key}


@router.delete("/v1/keys/{key_id}")
async def revoke_key(key_id: int, request: Request, user: User = UserDep):
    services = request.app.state.services
    if services.storage is not None:
        row = await services.storage.get_api_key(key_id)
        if row is None or row.user_id != user.id:
            raise HTTPException(404, "key not found")
        if row.name == CONSOLE_KEY_NAME:
            raise HTTPException(409, "the Console key is used by this dashboard and can't be revoked")
        row.revoked = True
        await services.storage.update_api_key(row)
    else:
        async with services.sessionmaker() as s:
            row = await s.get(ApiKey, key_id)
            if row is None or row.user_id != user.id:
                raise HTTPException(404, "key not found")
            if row.name == CONSOLE_KEY_NAME:
                raise HTTPException(409, "the Console key is used by this dashboard and can't be revoked")
            row.revoked = True
            await s.commit()
    return {"ok": True}
