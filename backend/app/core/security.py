"""Cybersecurity utilities and ASGI middleware: secret redaction, trusted proxy IP resolution,
streaming payload bounds, and security headers."""

from __future__ import annotations

import hmac
import ipaddress
import re
from functools import lru_cache

from fastapi.responses import JSONResponse
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}", re.I), r"\1***"),
    (
        re.compile(
            r"(?<![A-Za-z0-9_-])"
            r"(?:gsk_[A-Za-z0-9_]{8,}|AIza[0-9A-Za-z_-]{12,}|nvapi-[A-Za-z0-9_-]{8,}"
            r"|nr_live_[A-Za-z0-9_-]{8,}|nr_dev_[A-Za-z0-9_-]{6,}|sk-(?:proj-)?[A-Za-z0-9_-]{12,})"
        ),
        "***",
    ),
    (re.compile(r"([?&](?:api_key|key|token|secret)=)[^&\s\"'<>]+", re.I), r"\1***"),
    (re.compile(r"((?:x-byok-(?:groq|gemini|nvidia)|x-admin-token)\s*[:=]\s*)[^\s,;\"']+", re.I), r"\1***"),
)

_SENSITIVE_NO_STORE_PREFIXES = ("/auth/", "/v1/keys", "/v1/admin/", "/admin/", "/v1/public/config", "/v1/byok/verify")
_API_PREFIXES = ("/v1/", "/auth/", "/admin/", "/healthz")
_DOCS_PREFIXES = ("/docs", "/redoc", "/openapi.json")

_WEB_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' data:; "
    "img-src 'self' data: https://www.gravatar.com; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)


def redact_secrets(value: str) -> str:
    """Scrub API keys, bearer tokens, and secret query parameters from logs and error strings."""
    out = value
    for pat, repl in _SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out


def parse_ip(raw: str | None) -> str | None:
    """Validate and canonicalize an IPv4/IPv6 literal, unwrapping IPv4-mapped IPv6 addresses."""
    if not raw:
        return None
    candidate = raw.strip().strip('"').strip("'")
    if candidate.startswith("[") and "]" in candidate:
        candidate = candidate[1:candidate.index("]")]
    try:
        addr = ipaddress.ip_address(candidate)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return str(addr.ipv4_mapped)
    return str(addr)


@lru_cache(maxsize=16)
def trusted_networks(spec: str) -> tuple[bool, tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]]:
    """Parse FORWARDED_ALLOW_IPS CSV into (allow_all, networks)."""
    nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for part in (spec or "").split(","):
        item = part.strip()
        if not item:
            continue
        if item == "*":
            return True, ()
        try:
            nets.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            continue
    return False, tuple(nets)


def is_trusted_proxy(ip: str | None, spec: str) -> bool:
    """Return True if `ip` belongs to the configured trusted proxy CIDRs."""
    if not ip:
        return False
    allow_all, nets = trusted_networks(spec)
    if allow_all:
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in nets)


def _xff_client(raw_xff: str, trusted_spec: str) -> str | None:
    """Walk X-Forwarded-For from right to left and return the first untrusted valid IP."""
    parts = [p.strip() for p in raw_xff.split(",") if p.strip()]
    for part in reversed(parts):
        parsed = parse_ip(part)
        if parsed and not is_trusted_proxy(parsed, trusted_spec):
            return parsed
    for part in parts:
        parsed = parse_ip(part)
        if parsed:
            return parsed
    return None


def resolve_ips(request: Request, settings) -> tuple[str, str]:
    """Return `(client_ip, raw_peer_ip)` safely without blindly trusting spoofable headers."""
    raw_peer = parse_ip(request.client.host if request.client else None) or "unknown"
    trusted_spec = getattr(settings, "forwarded_allow_ips", "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16")
    peer_trusted = is_trusted_proxy(raw_peer, trusted_spec)

    secret = getattr(settings, "nr_proxy_shared_secret", "") or ""
    if secret:
        presented = (request.headers.get("x-nr-proxy-secret") or "").strip()
        secret_ok = bool(presented) and hmac.compare_digest(presented, secret)
    else:
        secret_ok = False

    trust_vercel = bool(getattr(settings, "nr_trust_vercel_headers", True))
    raw_vercel = (request.headers.get("x-vercel-forwarded-for") or "").strip()
    if raw_vercel and (peer_trusted or secret_ok or (trust_vercel and not secret)):
        for part in raw_vercel.split(","):
            parsed = parse_ip(part)
            if parsed:
                return parsed, raw_peer

    if peer_trusted or secret_ok:
        raw_xff = (request.headers.get("x-forwarded-for") or "").strip()
        if raw_xff:
            resolved = _xff_client(raw_xff, trusted_spec)
            if resolved:
                return resolved, raw_peer
        raw_real = (request.headers.get("x-real-ip") or "").strip()
        if parsed := parse_ip(raw_real):
            return parsed, raw_peer

    return raw_peer, raw_peer


class PayloadTooLargeError(Exception):
    """Raised when a streaming request body exceeds the route byte ceiling."""


class RequestSizeLimitMiddleware:
    """Enforce bounded HTTP request body sizes before JSON decoding buffers them into RAM."""

    def __init__(self, app: ASGIApp, default_max_bytes: int = 1_048_576, chat_max_bytes: int = 4_194_304):
        self.app = app
        self.default_max_bytes = default_max_bytes
        self.chat_max_bytes = chat_max_bytes

    def _limit_for(self, path: str) -> int:
        if path.startswith(("/v1/chat/completions", "/v1/route/plan", "/v1/shadow/replay", "/v1/knowledge")):
            return self.chat_max_bytes
        if path.startswith(("/auth/", "/v1/keys", "/v1/byok/verify", "/v1/feedback", "/v1/admin/", "/admin/")):
            return 131_072
        return self.default_max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method", "GET") not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return

        limit = self._limit_for(scope.get("path", "/"))
        headers = {k.lower(): v for k, v in scope.get("headers", ())}
        if b"content-length" in headers:
            try:
                if int(headers[b"content-length"].decode("ascii")) > limit:
                    resp = JSONResponse({"detail": "request payload too large"}, status_code=413)
                    await resp(scope, receive, send)
                    return
            except ValueError:
                pass

        seen = 0

        async def guarded_receive() -> Message:
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    raise PayloadTooLargeError
            return msg

        started = False

        async def track_send(msg: Message) -> None:
            nonlocal started
            if msg["type"] == "http.response.start":
                started = True
            await send(msg)

        try:
            await self.app(scope, guarded_receive, track_send)
        except PayloadTooLargeError:
            if not started:
                resp = JSONResponse({"detail": "request payload too large"}, status_code=413)
                await resp(scope, receive, send)


class SecurityHeadersMiddleware:
    """Attach HTTP security headers (XSS, framing, sniffing, referrer, permissions, and HSTS)."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "/")
        scheme = scope.get("scheme", "http")
        is_docs = path.startswith(_DOCS_PREFIXES)
        is_api = path.startswith(_API_PREFIXES)
        is_sensitive = any(path.startswith(p) for p in _SENSITIVE_NO_STORE_PREFIXES)

        async def send_with_headers(msg: Message) -> None:
            if msg["type"] == "http.response.start":
                raw = [
                    (k, v) for k, v in msg.get("headers", ())
                    if k.lower() not in (b"server", b"x-powered-by")
                ]
                present = {k.lower() for k, _ in raw}

                def add(name: bytes, val: bytes) -> None:
                    if name not in present:
                        raw.append((name, val))
                        present.add(name)

                add(b"x-content-type-options", b"nosniff")
                add(b"x-frame-options", b"DENY")
                add(b"referrer-policy", b"strict-origin-when-cross-origin")
                add(b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=(), usb=()")
                add(b"cross-origin-resource-policy", b"same-origin")
                if scheme == "https":
                    add(b"strict-transport-security", b"max-age=31536000; includeSubDomains")

                if is_sensitive:
                    add(b"cache-control", b"no-store")
                    add(b"pragma", b"no-cache")

                if is_api:
                    add(b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")
                elif not is_docs:
                    add(b"cross-origin-opener-policy", b"same-origin-allow-popups")
                    add(b"content-security-policy", _WEB_CSP.encode("ascii"))

                msg = {**msg, "headers": raw}
            await send(msg)

        await self.app(scope, receive, send_with_headers)
