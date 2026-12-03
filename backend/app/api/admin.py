"""Admin pages of the console: accounts (roles, suspension, removal) and the sign-up switch.

Every endpoint needs a signed-in admin session. An admin can't change or remove their own account, so a
deployment always keeps at least one admin; the owner account from NR_ADMIN_EMAIL is managed by the
environment and is read-only here.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app.api.accounts import EMAIL_RE, _user_dict, signup_open
from app.core.auth import CONSOLE_KEY_NAME, AdminUserDep, create_api_key
from app.core.passwords import hash_password
from app.db.catalyst import CatalystStore
from app.db.models import ApiKey, SessionRow, TraceRow, User
from app.db.repo import iso_utc, set_setting

router = APIRouter(prefix="/v1/admin")


class UserPatch(BaseModel):
    role: Literal["admin", "member"] | None = None
    disabled: bool | None = None


class NewUser(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(default="", max_length=80)
    role: Literal["admin", "member"] = "member"


class SignupSwitch(BaseModel):
    open: bool


def _owner_email(request: Request) -> str:
    return request.app.state.services.settings.nr_admin_email.strip().lower()


async def _target(s, request: Request, user_id: int, me: User) -> User:
    user = await s.get_user(user_id) if isinstance(s, CatalystStore) else await s.get(User, user_id)
    if user is None:
        raise HTTPException(404, "account not found")
    if user.id == me.id:
        raise HTTPException(409, "you can't change your own account here")
    if user.email == _owner_email(request):
        raise HTTPException(409, "the owner account is set in the deployment's environment")
    return user


@router.get("/users")
async def users(request: Request, me: User = AdminUserDep):
    services = request.app.state.services
    day = datetime.now(UTC) - timedelta(days=1)
    week = datetime.now(UTC) - timedelta(days=7)
    if services.storage is not None:
        snapshot = await services.storage.admin_user_metrics(day)
        rows, keys = snapshot["users"], snapshot["keys"]
        usage, recent = snapshot["usage"], snapshot["recent"]
        requests_24h = snapshot["requests_24h"]
    else:
        async with services.sessionmaker() as s:
            rows = (await s.execute(select(User).order_by(User.id))).scalars().all()
            keys = dict((await s.execute(select(ApiKey.user_id, func.count(ApiKey.id)).where(
                ApiKey.revoked.is_(False), ApiKey.user_id.is_not(None)).group_by(ApiKey.user_id))).all())
            usage = {uid: (n, last) for uid, n, last in (await s.execute(
                select(ApiKey.user_id, func.count(TraceRow.id), func.max(TraceRow.created_at))
                .join(TraceRow, TraceRow.api_key_id == ApiKey.id).where(ApiKey.user_id.is_not(None))
                .group_by(ApiKey.user_id))).all()}
            recent = dict((await s.execute(
                select(ApiKey.user_id, func.count(TraceRow.id)).join(TraceRow, TraceRow.api_key_id == ApiKey.id)
                .where(ApiKey.user_id.is_not(None), TraceRow.created_at >= day).group_by(ApiKey.user_id))).all())
            requests_24h = (await s.execute(select(func.count(TraceRow.id)).where(
                TraceRow.created_at >= day))).scalar_one()
    owner = _owner_email(request)
    data, active = [], 0
    for u in rows:
        n, last = usage.get(u.id, (0, None))
        last_aware = last.replace(tzinfo=UTC) if last is not None and last.tzinfo is None else last
        active += bool(last_aware and last_aware >= week)
        data.append({**_user_dict(u), "owner": u.email == owner, "you": u.id == me.id, "keys": keys.get(u.id, 0),
                     "requests": n, "requests_24h": recent.get(u.id, 0), "last_active": iso_utc(last)})
    settings = services.settings
    return {"data": data, "overview": {
        "accounts": len(rows), "admins": sum(u.role == "admin" for u in rows),
        "suspended": sum(bool(u.disabled) for u in rows), "active_7d": active, "requests_24h": requests_24h,
        "signup_open": await signup_open(services),
        "limits": {"per_minute": settings.user_rpm, "per_day": settings.user_daily_cap}}}


@router.post("/users", status_code=201)
async def create_user(body: NewUser, request: Request, me: User = AdminUserDep):
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "enter a valid email address")
    password_hash = await asyncio.to_thread(hash_password, body.password)
    services = request.app.state.services
    if services.storage is not None:
        storage = services.storage
        if await storage.get_user_by_email(email) is not None:
            raise HTTPException(409, "an account with this email already exists")
        user = User(email=email, name=body.name.strip() or email.split("@")[0], password_hash=password_hash,
                    role=body.role, disabled=False)
        try:
            await storage.create_user(user)
            await create_api_key(storage, CONSOLE_KEY_NAME, user.id)
        except Exception:
            if user.id:
                await storage.delete_keys_for_user(user.id)
                await storage.delete_user(user.id)
            if await storage.get_user_by_email(email) is not None:
                raise HTTPException(409, "an account with this email already exists") from None
            raise
    else:
        async with services.sessionmaker() as s:
            user = User(email=email, name=body.name.strip() or email.split("@")[0], password_hash=password_hash,
                        role=body.role)
            s.add(user)
            try:
                await s.flush()
            except IntegrityError:
                raise HTTPException(409, "an account with this email already exists") from None
            await create_api_key(s, CONSOLE_KEY_NAME, user.id)
            await s.commit()
    return {"user": _user_dict(user)}


@router.patch("/users/{user_id}")
async def update_user(user_id: int, body: UserPatch, request: Request, me: User = AdminUserDep):
    services = request.app.state.services
    if services.storage is not None:
        storage = services.storage
        user = await _target(storage, request, user_id, me)
        if body.role is not None:
            user.role = body.role
        if body.disabled is not None:
            user.disabled = body.disabled
            if body.disabled:
                await storage.delete_sessions_for_user(user.id)
        await storage.update_user(user)
    else:
        async with services.sessionmaker() as s:
            user = await _target(s, request, user_id, me)
            if body.role is not None:
                user.role = body.role
            if body.disabled is not None:
                user.disabled = body.disabled
                if body.disabled:  # sign them out everywhere; their keys are refused while suspended
                    await s.execute(delete(SessionRow).where(SessionRow.user_id == user.id))
            await s.commit()
    return {"user": _user_dict(user)}


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, request: Request, me: User = AdminUserDep):
    """Removes the account, ends its sessions and revokes its keys. Its past traces stay (visible to admins)."""
    services = request.app.state.services
    if services.storage is not None:
        storage = services.storage
        user = await _target(storage, request, user_id, me)
        await storage.delete_sessions_for_user(user.id)
        await storage.delete_keys_for_user(user.id)
        await storage.delete_user(user.id)
    else:
        async with services.sessionmaker() as s:
            user = await _target(s, request, user_id, me)
            await s.execute(delete(SessionRow).where(SessionRow.user_id == user.id))
            # Detach the keys too: a later account could be given the same id and must not inherit this traffic.
            await s.execute(update(ApiKey).where(ApiKey.user_id == user.id).values(revoked=True, user_id=None))
            await s.delete(user)
            await s.commit()
    if services.free_calls is not None:
        await services.free_calls.reset(services.persistence, user.id)
    return {"ok": True}


@router.put("/signup")
async def set_signup(body: SignupSwitch, request: Request, me: User = AdminUserDep):
    await set_setting(request.app.state.services.persistence, "signup_open", body.open)
    return {"signup_open": body.open}
