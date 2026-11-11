import hashlib
import hmac
import secrets

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select

from app.core.config import DEFAULT_ADMIN_TOKEN, DEFAULT_DEV_KEY
from app.db.models import ApiKey

DEMO_KEY_ID = -1  # api_key_id recorded on traces made with the public demo key


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> str:
    return "nr_live_" + secrets.token_urlsafe(24)


async def require_api_key(request: Request, authorization: str = Header(default="")) -> int | None:
    """Returns the api_keys.id (None for the dev key). Raises 401 otherwise.
    GET requests may pass the key as `?api_key=` because browsers' EventSource can't set headers."""
    token = authorization.removeprefix("Bearer ").strip()
    if not token and request.method == "GET":
        token = request.query_params.get("api_key", "").strip()
    if not token:
        raise HTTPException(401, "missing bearer API key")
    services = request.app.state.services
    settings = services.settings
    dev = settings.dev_api_key
    dev_allowed = bool(dev) and not (settings.production and dev == DEFAULT_DEV_KEY)
    if dev_allowed and hmac.compare_digest(token, dev):
        return None
    demo = settings.public_demo_key
    if demo and hmac.compare_digest(token, demo):
        request.state.demo = True
        return DEMO_KEY_ID
    async with services.sessionmaker() as s:
        row = (await s.execute(select(ApiKey).where(ApiKey.key_hash == hash_key(token),
                                                    ApiKey.revoked.is_(False)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(401, "invalid API key")
    return row.id


async def require_admin(request: Request, x_admin_token: str = Header(default="")) -> None:
    settings = request.app.state.services.settings
    expected = settings.admin_token
    if settings.production and expected == DEFAULT_ADMIN_TOKEN:
        raise HTTPException(403, "admin endpoints are disabled until ADMIN_TOKEN is set")
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(403, "admin token required")


ApiKeyDep = Depends(require_api_key)
AdminDep = Depends(require_admin)
