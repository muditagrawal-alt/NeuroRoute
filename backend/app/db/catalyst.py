"""Persistent Catalyst CloudScale Data Store adapter.

AppSail's container filesystem is not a durable database. This adapter stores account and
experience records in Catalyst Data Store and traces in indexed rows with compressed payloads.
SQLite remains the default for local development and the test suite.

The Catalyst Python SDK is request-scoped in AppSail. The ASGI middleware binds the SDK app to
the current request using ``set_catalyst_app`` before any store method is called.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import zlib
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.db.models import ApiKey, ExperienceRow, SessionRow, User

log = logging.getLogger(__name__)

RECORDS = "NRRecords"
TRACES = "NRTraces"
TRACE_PARTS = "NRTraceParts"
EXPERIENCE = "NRExperience"
TABLES = (RECORDS, TRACES, TRACE_PARTS, EXPERIENCE)
REQUIRED_COLUMNS = {
    RECORDS: ("RecordType", "RecordKey", "Payload"),
    TRACES: ("TraceID", "CreatedAt", "ApiKeyID", "PromptPreview", "FinalTier", "Terminated", "RiskLevel", "Payload"),
    TRACE_PARTS: ("TraceID", "Seq", "Payload"),
    EXPERIENCE: ("RecordKey", "Profile", "Embedder", "ExperienceKey", "Vector", "Labels", "Source", "UpdatedAt"),
}
_PAGE_SIZE = 300  # Catalyst ZCQL returns at most 300 rows without pagination.
_TEXT_CHUNK_SIZE = 8_000  # Text columns are limited to 10,000 characters.
_PARTS_MARKER = "@parts:"

_current_app: ContextVar[Any | None] = ContextVar("neuroroute_catalyst_app", default=None)


def set_catalyst_app(app) -> Token:
    """Bind the AppSail SDK instance to the current async request/task."""
    return _current_app.set(app)


def reset_catalyst_app(token: Token) -> None:
    _current_app.reset(token)


def _app():
    app = _current_app.get()
    if app is None:
        raise RuntimeError("Catalyst Data Store access requires a request-scoped Catalyst SDK app")
    return app


def _quote(value: str) -> str:
    """Escape a string literal for ZCQL. Values never enter query syntax unquoted."""
    return "'" + value.replace("'", "''") + "'"


def _field(row: dict, name: str, default=None):
    if name in row:
        return row[name]
    upper = name.upper()
    if upper in row:
        return row[upper]
    lower = name.lower()
    if lower in row:
        return row[lower]
    return default


def _parse_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=value.tzinfo or UTC)
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        # Catalyst's SDK examples return ``YYYY-MM-DD HH:MM:SS:mmm``.
        try:
            parsed = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S:%f")
        except ValueError:
            parsed = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
    return parsed.replace(tzinfo=parsed.tzinfo or UTC)


def _datetime_value(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def _int_or_none(value: Any) -> int | None:
    return int(value) if value not in (None, "") else None


def _json_encode(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, default=str)


def _payload_encode(value: Any) -> str:
    raw = _json_encode(value).encode("utf-8")
    return base64.b64encode(zlib.compress(raw, level=6)).decode("ascii")


def _payload_decode(value: str | None) -> Any:
    if not value:
        return None
    try:
        return json.loads(zlib.decompress(base64.b64decode(value)).decode("utf-8"))
    except (ValueError, zlib.error, json.JSONDecodeError) as exc:
        raise RuntimeError("Catalyst Data Store contains a corrupt NeuroRoute payload") from exc


def _response_rows(response: Any, table_name: str) -> list[dict]:
    """Unwrap the SDK's ZCQL response (one ``{table_name: row}`` object per record)."""
    if response is None:
        return []
    if isinstance(response, dict):
        data = response.get("data") or response.get("content")
        if isinstance(data, list):
            return _response_rows(data, table_name)
        nested = next((value for key, value in response.items()
                       if key.lower() == table_name.lower() and isinstance(value, dict)), None)
        if nested is not None:
            return [nested]
        has_row_id = any(k in response for k in ("ROWID", "rowid", "RowID"))
        has_count = any("count" in str(k).lower() for k in response)
        return [response] if has_row_id or has_count else []
    if not isinstance(response, (list, tuple)):
        return []
    rows = []
    for item in response:
        if not isinstance(item, dict):
            continue
        nested = item.get(table_name)
        if isinstance(nested, dict):
            rows.append(nested)
        elif any(k in item for k in ("ROWID", "rowid", "RowID")):
            rows.append(item)
        elif any("count" in str(k).lower() for k in item):
            rows.append(item)
        else:
            # Some SDK versions use the lower-cased table name in the envelope.
            for key, value in item.items():
                if key.lower() == table_name.lower() and isinstance(value, dict):
                    rows.append(value)
                    break
    return rows


def _trace_columns(trace_data: dict) -> dict:
    """Return the indexed Catalyst row fields corresponding to the SQLAlchemy TraceRow."""
    created = trace_data.get("created_at")
    if isinstance(created, (float, int)):
        created = datetime.fromtimestamp(created, UTC)
    elif isinstance(created, str):
        created = _parse_datetime(created)
    return {
        "TraceID": str(trace_data["id"]),
        "CreatedAt": _datetime_value(created),
        "ApiKeyID": trace_data.get("owner"),
        "PromptPreview": str(trace_data.get("prompt_preview", ""))[:9_900],
        "RiskLevel": str(trace_data.get("risk_level", "low"))[:16],
        "FinalTier": str(trace_data.get("final_tier", ""))[:8],
        "Terminated": str(trace_data.get("terminated", ""))[:32],
    }


def _trace_row_dict(row: dict, payload: dict | None = None, *, include_steps: bool = False) -> dict:
    """Map an indexed Catalyst row and its compressed payload to the existing API trace shape."""
    data = payload or {}
    result = {
        "id": _field(row, "TraceID"),
        "created_at": (_parse_datetime(_field(row, "CreatedAt")) or
                       _parse_datetime(data.get("created_at")) or datetime.now(UTC)).isoformat(),
        "api_key_id": _int_or_none(_field(row, "ApiKeyID", data.get("api_key_id"))),
        "preset": data.get("preset", "auto"),
        "prompt_preview": _field(row, "PromptPreview", ""),
        "features": data.get("features", {}),
        "complexity": float(data.get("complexity", 0) or 0),
        "estimator": data.get("estimator", ""),
        "risk_level": _field(row, "RiskLevel", "low"),
        "risk_reasons": data.get("risk_reasons", []),
        "plan": data.get("plan", {}),
        "plan_nodes": data.get("plan_nodes", []),
        "initial_tier": data.get("initial_tier", ""),
        "final_tier": _field(row, "FinalTier", ""),
        "escalations": data.get("escalations", []),
        "confidence": float(data.get("confidence", 0) or 0),
        "confidence_detail": data.get("confidence_detail", {}),
        "terminated": _field(row, "Terminated", ""),
        "latency_ms": int(data.get("latency_ms", 0) or 0),
        "llm_calls": int(data.get("llm_calls", 0) or 0),
        "tokens_in": int(data.get("tokens_in", 0) or 0),
        "tokens_out": int(data.get("tokens_out", 0) or 0),
        "shadow_cost_usd": float(data.get("shadow_cost_usd", 0) or 0),
        "baseline_cost_usd": float(data.get("baseline_cost_usd", 0) or 0),
        "providers": data.get("providers", []),
        "error": data.get("error"),
        "feedback_rating": _int_or_none(data.get("feedback_rating")),
        "feedback_correct": data.get("feedback_correct"),
    }
    if include_steps:
        result["steps"] = data.get("steps", [])
    return result


class CatalystStore:
    """Async repository over Catalyst Data Store's synchronous Python SDK."""

    def __init__(self):
        self._schema_checked = False
        self._schema_lock = asyncio.Lock()
        self._knowledge_locks: dict[str, asyncio.Lock] = {}

    async def _sync(self, function, *args, **kwargs):
        return await asyncio.to_thread(function, *args, **kwargs)

    @staticmethod
    def _table(table_name: str):
        return _app().datastore().table(table_name)

    @staticmethod
    def _select_sync(table_name: str, where: list[str] | None = None, *, fields: str = "*",
                     order_by: str = "", limit: int = _PAGE_SIZE, offset: int = 0) -> list[dict]:
        query = f"SELECT {fields} FROM {table_name}"
        if where:
            if len(where) > 5:
                raise ValueError("Catalyst ZCQL supports at most five WHERE conditions per query")
            query += " WHERE " + " AND ".join(where)
        if order_by:
            query += f" ORDER BY {order_by}"
        query += f" LIMIT {offset},{limit}"
        response = _app().zcql().execute_query(query)
        return _response_rows(response, table_name)

    @staticmethod
    def _count_sync(table_name: str, where: list[str] | None = None) -> int:
        query = f"SELECT COUNT(ROWID) AS TotalCount FROM {table_name}"
        if where:
            if len(where) > 5:
                raise ValueError("Catalyst ZCQL supports at most five WHERE conditions per query")
            query += " WHERE " + " AND ".join(where)
        response = _app().zcql().execute_query(query)
        rows = _response_rows(response, table_name)
        if not rows and isinstance(response, list):
            for item in response:
                if isinstance(item, dict):
                    rows.append(item.get(table_name, item))
        if not rows:
            return 0
        row = rows[0]
        count = _field(row, "TotalCount")
        if count is None:
            count = next((value for key, value in row.items() if "count" in str(key).lower()), 0)
        return int(count or 0)

    @staticmethod
    def _paged_sync(table_name: str, where: list[str] | None = None, *, order_by: str = "",
                    max_rows: int | None = None) -> list[dict]:
        rows = []
        offset = 0
        while max_rows is None or len(rows) < max_rows:
            count = min(_PAGE_SIZE, max_rows - len(rows)) if max_rows is not None else _PAGE_SIZE
            page = CatalystStore._select_sync(table_name, where, order_by=order_by, limit=count, offset=offset)
            rows.extend(page)
            if len(page) < count:
                break
            offset += len(page)
        return rows

    @staticmethod
    def _insert_sync(table_name: str, values: dict) -> dict:
        return CatalystStore._table(table_name).insert_row(values)

    @staticmethod
    def _update_sync(table_name: str, rowid: int, values: dict) -> dict:
        return CatalystStore._table(table_name).update_row({**values, "ROWID": int(rowid)})

    @staticmethod
    def _delete_sync(table_name: str, rowid: int):
        return CatalystStore._table(table_name).delete_row(int(rowid))

    @staticmethod
    def _get_sync(table_name: str, rowid: int) -> dict:
        return CatalystStore._table(table_name).get_row(int(rowid))

    @staticmethod
    def _record_key(record_type: str, key: str) -> str:
        if record_type == "User":
            key = hashlib.sha256(key.strip().lower().encode("utf-8")).hexdigest()
        return f"{record_type.lower()}:{key}"

    async def validate_schema(self) -> None:
        """Fail health checks clearly until the four required console tables are provisioned."""
        if self._schema_checked:
            return
        async with self._schema_lock:
            if self._schema_checked:
                return
            try:
                for table_name in TABLES:
                    fields = ",".join(REQUIRED_COLUMNS[table_name])
                    await self._sync(self._select_sync, table_name, None, fields=fields, limit=1)
            except Exception as exc:
                log.exception("Catalyst Data Store schema is unavailable")
                raise RuntimeError(
                    "Catalyst Data Store is not initialized. Create the NRRecords, NRTraces, "
                    "NRTraceParts, and NRExperience tables with the schema in docs/CATALYST_DATA_STORE.md."
                ) from exc
            self._schema_checked = True

    async def _select(self, table_name: str, where: list[str] | None = None, *, fields: str = "*",
                      order_by: str = "", limit: int = _PAGE_SIZE, offset: int = 0) -> list[dict]:
        return await self._sync(self._select_sync, table_name, where, fields=fields,
                                order_by=order_by, limit=limit, offset=offset)

    async def _paged(self, table_name: str, where: list[str] | None = None, *, order_by: str = "",
                     max_rows: int | None = None) -> list[dict]:
        return await self._sync(self._paged_sync, table_name, where, order_by=order_by, max_rows=max_rows)

    async def _one_record(self, record_type: str, key: str) -> dict | None:
        rows = await self._select(RECORDS, [f"RecordKey={_quote(self._record_key(record_type, key))}"], limit=1)
        return rows[0] if rows else None

    async def _insert_record(self, record_type: str, key: str, payload: dict) -> dict:
        values = {"RecordType": record_type, "RecordKey": self._record_key(record_type, key),
                  "Payload": _payload_encode(payload)}
        return await self._sync(self._insert_sync, RECORDS, values)

    async def _update_record(self, row: dict, payload: dict) -> None:
        await self._sync(self._update_sync, RECORDS, int(_field(row, "ROWID")),
                         {"Payload": _payload_encode(payload)})

    async def validate_user_table(self) -> None:
        await self.validate_schema()

    async def count_users(self) -> int:
        return await self._sync(self._count_sync, RECORDS, ["RecordType='User'"])

    async def get_user(self, user_id: int) -> User | None:
        try:
            row = await self._sync(self._get_sync, RECORDS, int(user_id))
        except Exception:
            return None
        if _field(row, "RecordType") != "User":
            return None
        payload = _payload_decode(_field(row, "Payload")) or {}
        return User(id=int(_field(row, "ROWID")), email=payload["email"], name=payload["name"],
                    password_hash=payload["password_hash"], role=payload.get("role", "member"),
                    disabled=payload.get("disabled", False), created_at=_parse_datetime(payload.get("created_at")))

    async def get_user_by_email(self, email: str) -> User | None:
        row = await self._one_record("User", email.strip().lower())
        return self._user_from_row(row) if row else None

    @staticmethod
    def _user_from_row(row: dict) -> User:
        payload = _payload_decode(_field(row, "Payload")) or {}
        return User(id=int(_field(row, "ROWID")), email=payload["email"], name=payload["name"],
                    password_hash=payload["password_hash"], role=payload.get("role", "member"),
                    disabled=payload.get("disabled", False), created_at=_parse_datetime(payload.get("created_at")))

    async def create_user(self, user: User) -> User:
        created = user.created_at or datetime.now(UTC)
        payload = {"email": user.email, "name": user.name, "password_hash": user.password_hash,
                   "role": user.role or "member", "disabled": bool(user.disabled),
                   "created_at": _datetime_value(created)}
        response = await self._insert_record("User", user.email.strip().lower(), payload)
        user.id = int(_field(response, "ROWID"))
        user.created_at = created
        return user

    async def list_users(self) -> list[User]:
        rows = await self._paged(RECORDS, ["RecordType='User'"], order_by="ROWID ASC")
        return [self._user_from_row(row) for row in rows]

    async def update_user(self, user: User) -> None:
        row = await self._sync(self._get_sync, RECORDS, int(user.id))
        if _field(row, "RecordType") != "User":
            raise LookupError("account not found")
        payload = {"email": user.email, "name": user.name, "password_hash": user.password_hash,
                   "role": user.role, "disabled": bool(user.disabled),
                   "created_at": _datetime_value(user.created_at)}
        await self._update_record(row, payload)

    async def delete_user(self, user_id: int) -> None:
        await self._sync(self._delete_sync, RECORDS, int(user_id))

    async def _api_key_from_row(self, row: dict) -> ApiKey:
        payload = _payload_decode(_field(row, "Payload")) or {}
        return ApiKey(id=int(_field(row, "ROWID")), name=payload.get("name", ""),
                      key_hash=payload["key_hash"], prefix=payload["prefix"],
                      created_at=_parse_datetime(payload.get("created_at")),
                      revoked=bool(payload.get("revoked", False)), user_id=_int_or_none(payload.get("user_id")),
                      last_used_at=_parse_datetime(payload.get("last_used_at")))

    async def create_api_key(self, key: ApiKey) -> ApiKey:
        created = key.created_at or datetime.now(UTC)
        payload = {"name": key.name, "key_hash": key.key_hash, "prefix": key.prefix,
                   "created_at": _datetime_value(created), "revoked": bool(key.revoked),
                   "last_used_at": _datetime_value(key.last_used_at), "user_id": key.user_id}
        response = await self._insert_record("ApiKey", key.key_hash, payload)
        key.id = int(_field(response, "ROWID"))
        key.created_at = created
        return key

    async def get_api_key(self, key_id: int) -> ApiKey | None:
        try:
            row = await self._sync(self._get_sync, RECORDS, int(key_id))
        except Exception:
            return None
        if _field(row, "RecordType") != "ApiKey":
            return None
        return await self._api_key_from_row(row)

    async def find_api_key_by_hash(self, key_hash: str) -> ApiKey | None:
        row = await self._one_record("ApiKey", key_hash)
        return await self._api_key_from_row(row) if row else None

    async def list_api_keys(self, user_id: int | None = None, *, active_only: bool = False) -> list[ApiKey]:
        rows = await self._paged(RECORDS, ["RecordType='ApiKey'"], order_by="ROWID ASC")
        result = []
        for row in rows:
            key = await self._api_key_from_row(row)
            if (user_id is None or key.user_id == user_id) and (not active_only or not key.revoked):
                result.append(key)
        return result

    async def count_active_keys(self, user_id: int) -> int:
        return len(await self.list_api_keys(user_id, active_only=True))

    async def key_ids_of(self, user_id: int) -> set[int]:
        return {key.id for key in await self.list_api_keys(user_id)}

    async def find_console_key(self, user_id: int, name: str) -> ApiKey | None:
        for key in await self.list_api_keys(user_id):
            if key.name == name and not key.revoked:
                return key
        return None

    async def update_api_key(self, key: ApiKey) -> None:
        row = await self._sync(self._get_sync, RECORDS, int(key.id))
        if _field(row, "RecordType") != "ApiKey":
            raise LookupError("API key not found")
        payload = {"name": key.name, "key_hash": key.key_hash, "prefix": key.prefix,
                   "created_at": _datetime_value(key.created_at), "revoked": bool(key.revoked),
                   "last_used_at": _datetime_value(key.last_used_at), "user_id": key.user_id}
        await self._update_record(row, payload)

    async def delete_keys_for_user(self, user_id: int) -> None:
        for key in await self.list_api_keys(user_id):
            key.revoked, key.user_id = True, None
            await self.update_api_key(key)

    async def add_session(self, session: SessionRow) -> SessionRow:
        created = session.created_at or datetime.now(UTC)
        response = await self._insert_record("Session", session.token_hash,
                                  {"token_hash": session.token_hash, "user_id": int(session.user_id),
                                   "created_at": _datetime_value(created),
                                   "expires_at": _datetime_value(session.expires_at)})
        session.id = int(_field(response, "ROWID"))
        session.created_at = created
        return session

    async def find_session(self, token_hash: str) -> SessionRow | None:
        row = await self._one_record("Session", token_hash)
        if row is None:
            return None
        payload = _payload_decode(_field(row, "Payload")) or {}
        return SessionRow(id=int(_field(row, "ROWID")), token_hash=token_hash,
                          user_id=int(payload["user_id"]),
                          created_at=_parse_datetime(payload.get("created_at")),
                          expires_at=_parse_datetime(payload.get("expires_at")))

    async def delete_session(self, token_hash: str) -> None:
        row = await self._one_record("Session", token_hash)
        if row:
            await self._sync(self._delete_sync, RECORDS, int(_field(row, "ROWID")))

    async def delete_sessions_for_user(self, user_id: int) -> None:
        rows = await self._paged(RECORDS, ["RecordType='Session'"])
        for row in rows:
            payload = _payload_decode(_field(row, "Payload")) or {}
            if int(payload.get("user_id", -1)) == int(user_id):
                await self._sync(self._delete_sync, RECORDS, int(_field(row, "ROWID")))

    async def delete_expired_sessions(self) -> None:
        now = datetime.now(UTC)
        rows = await self._paged(RECORDS, ["RecordType='Session'"])
        for row in rows:
            payload = _payload_decode(_field(row, "Payload")) or {}
            expires = _parse_datetime(payload.get("expires_at"))
            if expires is not None and expires < now:
                await self._sync(self._delete_sync, RECORDS, int(_field(row, "ROWID")))

    async def delete_session_records(self, user_id: int) -> None:
        await self.delete_sessions_for_user(user_id)

    async def get_setting(self, key: str, default: Any) -> Any:
        row = await self._one_record("Setting", key)
        if row is None:
            return default
        payload = _payload_decode(_field(row, "Payload")) or {}
        return payload.get("v", default)

    async def set_setting(self, key: str, value: Any) -> None:
        row = await self._one_record("Setting", key)
        payload = {"v": value}
        if row is None:
            await self._insert_record("Setting", key, payload)
        else:
            await self._update_record(row, payload)

    async def list_knowledge_documents(self) -> list[tuple[str, str | None]]:
        """Read admin-managed Markdown from NRRecords and its chunk rows in NRTraceParts."""
        documents = await self._paged(RECORDS, ["RecordType='KnowledgeDoc'"])
        metadata = [_payload_decode(_field(row, "Payload")) or {} for row in documents]
        blob_ids = [str(item["blob_id"]) for item in metadata if not item.get("deleted") and item.get("blob_id")]
        chunks: dict[str, list[str]] = {}
        for start in range(0, len(blob_ids), 100):
            ids = blob_ids[start:start + 100]
            query = "TraceID IN (" + ",".join(_quote(blob_id) for blob_id in ids) + ")"
            for row in await self._select(TRACE_PARTS, [query], order_by="TraceID ASC, Seq ASC"):
                chunks.setdefault(str(_field(row, "TraceID")), []).append(str(_field(row, "Payload", "")))
        result = []
        for item in metadata:
            source = item.get("source")
            if not source:
                continue
            if item.get("deleted"):
                result.append((str(source), None))
                continue
            blob_id = item.get("blob_id")
            if not blob_id:
                continue
            encoded = "".join(chunks.get(str(blob_id), []))
            decoded = _payload_decode(encoded) if encoded else None
            if not isinstance(decoded, dict) or not isinstance(decoded.get("text"), str):
                raise RuntimeError(f"Catalyst knowledge document {source!r} has missing or invalid chunks")
            result.append((str(source), decoded["text"]))
        return result

    async def _delete_knowledge_blob(self, blob_id: str | None) -> None:
        if not blob_id:
            return
        rows = await self._paged(TRACE_PARTS, [f"TraceID={_quote(blob_id)}"])
        for row in rows:
            await self._sync(self._delete_sync, TRACE_PARTS, int(_field(row, "ROWID")))

    async def _write_parts(self, blob_id: str, encoded: str) -> None:
        try:
            for seq, start in enumerate(range(0, len(encoded), _TEXT_CHUNK_SIZE)):
                await self._sync(self._insert_sync, TRACE_PARTS, {
                    "TraceID": blob_id, "Seq": seq, "Payload": encoded[start:start + _TEXT_CHUNK_SIZE]})
        except Exception:
            await self._delete_knowledge_blob(blob_id)
            raise

    async def _read_parts(self, blob_id: str) -> str:
        parts = await self._select(TRACE_PARTS, [f"TraceID={_quote(blob_id)}"], order_by="Seq ASC")
        if not parts:
            raise RuntimeError(f"Catalyst payload {blob_id!r} has missing chunks")
        return "".join(str(_field(part, "Payload", "")) for part in parts)

    async def save_knowledge_document(self, source: str, text: str) -> None:
        """Write new immutable content chunks before switching the document metadata pointer."""
        lock = self._knowledge_locks.setdefault(source, asyncio.Lock())
        async with lock:
            existing = await self._one_record("KnowledgeDoc", source)
            previous = _payload_decode(_field(existing, "Payload")) if existing else None
            blob_id = "d" + uuid4().hex[:24]
            encoded = _payload_encode({"text": text})
            pieces = [encoded[start:start + _TEXT_CHUNK_SIZE]
                      for start in range(0, len(encoded), _TEXT_CHUNK_SIZE)] or [""]
            try:
                for seq, piece in enumerate(pieces):
                    await self._sync(self._insert_sync, TRACE_PARTS,
                                     {"TraceID": blob_id, "Seq": seq, "Payload": piece})
                metadata = {"source": source, "blob_id": blob_id, "parts": len(pieces)}
                if existing:
                    await self._update_record(existing, metadata)
                else:
                    await self._insert_record("KnowledgeDoc", source, metadata)
            except Exception:
                await self._delete_knowledge_blob(blob_id)
                raise
            if previous:
                await self._delete_knowledge_blob(previous.get("blob_id"))

    async def delete_knowledge_document(self, source: str) -> bool:
        row = await self._one_record("KnowledgeDoc", source)
        metadata = (_payload_decode(_field(row, "Payload")) or {}) if row else {}
        tombstone = {"source": source, "deleted": True}
        if row is None:
            await self._insert_record("KnowledgeDoc", source, tombstone)
        else:
            await self._update_record(row, tombstone)
        await self._delete_knowledge_blob(metadata.get("blob_id"))
        return True

    async def _read_trace_payload(self, row: dict) -> dict:
        inline = _field(row, "Payload")
        if inline:
            if not str(inline).startswith(_PARTS_MARKER):
                return _payload_decode(inline) or {}
            blob_id = str(inline)[len(_PARTS_MARKER):]
        else:
            # Read pre-pointer rows created by earlier versions of this adapter.
            blob_id = str(_field(row, "TraceID"))
        encoded = await self._read_parts(blob_id)
        return _payload_decode(encoded) or {}

    async def _read_trace_payloads(self, rows: list[dict]) -> dict[str, dict]:
        result: dict[str, dict] = {}
        parts_for_trace: dict[str, str] = {}
        parts_ids = []
        for row in rows:
            trace_id = str(_field(row, "TraceID"))
            inline = str(_field(row, "Payload", "") or "")
            if inline.startswith(_PARTS_MARKER):
                blob_id = inline[len(_PARTS_MARKER):]
                parts_for_trace[trace_id] = blob_id
                parts_ids.append(blob_id)
            elif not inline:
                # Read pre-pointer rows created by earlier versions of this adapter.
                parts_for_trace[trace_id] = trace_id
                parts_ids.append(trace_id)
            else:
                result[trace_id] = _payload_decode(inline) or {}
        grouped: dict[str, list[str]] = {}
        if parts_ids:
            for start in range(0, len(parts_ids), 100):
                ids = parts_ids[start:start + 100]
                literals = ",".join(_quote(trace_id) for trace_id in ids)
                parts = await self._select(TRACE_PARTS, [f"TraceID IN ({literals})"], order_by="TraceID ASC, Seq ASC")
                for part in parts:
                    grouped.setdefault(str(_field(part, "TraceID")), []).append(str(_field(part, "Payload", "")))
        for trace_id, blob_id in parts_for_trace.items():
            if blob_id not in grouped:
                raise RuntimeError(f"Catalyst trace payload {trace_id!r} has missing chunks")
            result[trace_id] = _payload_decode("".join(grouped[blob_id])) or {}
        return result

    async def save_trace(self, trace, api_key_id: int | None) -> None:
        data = trace.to_dict()
        data["owner"] = api_key_id
        indexed = _trace_columns(data)
        # Match TraceRow exactly; the original request body and transient owner fields are not retained.
        data["created_at"] = indexed["CreatedAt"]
        data["api_key_id"] = api_key_id
        data.pop("owner", None)
        data.pop("client_ref", None)
        data.pop("shield_flags", None)
        data.pop("cache", None)
        encoded = _payload_encode(data)
        if len(encoded) <= 9_500:
            await self._sync(self._insert_sync, TRACES, {**indexed, "Payload": encoded})
            return
        blob_id = "t" + uuid4().hex[:24]
        await self._write_parts(blob_id, encoded)
        try:
            await self._sync(self._insert_sync, TRACES,
                             {**indexed, "Payload": _PARTS_MARKER + blob_id})
        except Exception:
            await self._delete_knowledge_blob(blob_id)
            raise

    def _trace_where(self, scope: set[int] | None = None, *, since: datetime | None = None,
                     tier: str | None = None, terminated: str | None = None,
                     risk: str | None = None, q: str | None = None) -> list[str]:
        where = []
        if scope is not None:
            if not scope:
                return ["TraceID='__neuroroute_empty_scope__'"]
            where.append("ApiKeyID IN (" + ",".join(str(int(i)) for i in sorted(scope)) + ")")
        if since is not None:
            where.append(f"CreatedAt>={_quote(_datetime_value(since))}")
        if tier:
            where.append(f"FinalTier={_quote(tier)}")
        if terminated:
            where.append(f"Terminated={_quote(terminated)}")
        if risk:
            where.append(f"RiskLevel={_quote(risk)}")
        if q:
            pattern = q.replace("*", "?")
            where.append(f"PromptPreview LIKE {_quote('*' + pattern + '*')}")
        return where

    async def list_traces(self, limit: int, offset: int, scope: set[int] | None,
                          tier: str | None, terminated: str | None, risk: str | None,
                          q: str | None) -> tuple[list[dict], int]:
        where = self._trace_where(scope, tier=tier, terminated=terminated, risk=risk, q=q)
        total = await self._sync(self._count_sync, TRACES, where)
        rows = await self._select(TRACES, where, order_by="CreatedAt DESC", limit=limit, offset=offset)
        payloads = await self._read_trace_payloads(rows)
        return [_trace_row_dict(row, payloads.get(str(_field(row, "TraceID")))) for row in rows], total

    async def get_trace(self, trace_id: str, scope: set[int] | None) -> dict | None:
        where = [f"TraceID={_quote(trace_id)}"]
        if scope is not None:
            if not scope:
                return None
            where.append("ApiKeyID IN (" + ",".join(str(int(i)) for i in sorted(scope)) + ")")
        rows = await self._select(TRACES, where, limit=1)
        if not rows:
            return None
        return _trace_row_dict(rows[0], await self._read_trace_payload(rows[0]), include_steps=True)

    async def set_feedback(self, trace_id: str, rating: int | None, correct: bool | None,
                           scope: set[int] | None) -> bool:
        row = await self._find_trace(trace_id, scope)
        if row is None:
            return False
        data = await self._read_trace_payload(row)
        data["feedback_rating"], data["feedback_correct"] = rating, correct
        encoded = _payload_encode(data)
        old_payload = str(_field(row, "Payload", "") or "")
        old_blob = (old_payload[len(_PARTS_MARKER):] if old_payload.startswith(_PARTS_MARKER)
                    else trace_id if not old_payload else None)
        if len(encoded) <= 9_500:
            await self._sync(self._update_sync, TRACES, int(_field(row, "ROWID")), {"Payload": encoded})
            if old_blob:
                await self._delete_knowledge_blob(old_blob)
            return True
        blob_id = "t" + uuid4().hex[:24]
        await self._write_parts(blob_id, encoded)
        try:
            await self._sync(self._update_sync, TRACES, int(_field(row, "ROWID")),
                             {"Payload": _PARTS_MARKER + blob_id})
        except Exception:
            await self._delete_knowledge_blob(blob_id)
            raise
        if old_blob:
            try:
                await self._delete_knowledge_blob(old_blob)
            except Exception:
                log.warning("could not remove superseded trace chunks for %s", trace_id, exc_info=True)
        return True

    async def _find_trace(self, trace_id: str, scope: set[int] | None = None) -> dict | None:
        where = [f"TraceID={_quote(trace_id)}"]
        if scope is not None:
            if not scope:
                return None
            where.append("ApiKeyID IN (" + ",".join(str(int(i)) for i in sorted(scope)) + ")")
        rows = await self._select(TRACES, where, limit=1)
        return rows[0] if rows else None

    async def _traces_since(self, since: datetime, scope: set[int] | None = None) -> list[dict]:
        return await self._paged(TRACES, self._trace_where(scope, since=since), order_by="CreatedAt ASC")

    async def summary(self, window: str, scope: set[int] | None) -> dict:
        from app.db.repo import WINDOWS, _pct

        since = datetime.now(UTC) - WINDOWS.get(window, WINDOWS["24h"])
        rows = await self._traces_since(since, scope)
        n = len(rows)
        payloads = await self._read_trace_payloads(rows)
        traces = [_trace_row_dict(row, payloads.get(str(_field(row, "TraceID")))) for row in rows]
        cost = sum(float(trace["shadow_cost_usd"] or 0) for trace in traces)
        baseline = sum(float(trace["baseline_cost_usd"] or 0) for trace in traces)
        confidence = [float(trace["confidence"] or 0) for trace in traces]
        calls = [int(trace["llm_calls"] or 0) for trace in traces]
        latencies = sorted(int(trace["latency_ms"] or 0) for trace in traces)
        escalated = repaired = 0
        judged = []
        tier_mix, risk_mix = {}, {}
        for row, trace in zip(rows, traces, strict=True):
            payload = payloads.get(str(_field(row, "TraceID")), {})
            escalations = payload.get("escalations") or []
            escalated += any(not e.get("repair") for e in escalations)
            repaired += any(e.get("repair") for e in escalations)
            correct = trace["feedback_correct"]
            if correct is not None:
                judged.append(_bool(correct))
            tier = _field(row, "FinalTier") or "-"
            risk = _field(row, "RiskLevel") or "-"
            tier_mix[tier] = tier_mix.get(tier, 0) + 1
            risk_mix[risk] = risk_mix.get(risk, 0) + 1
        success_rate = sum(judged) / len(judged) if judged else None
        successes = n * success_rate if success_rate is not None else n
        return {
            "window": window, "requests": n, "shadow_cost_usd": round(cost, 6),
            "baseline_cost_usd": round(baseline, 6), "saved_usd": round(baseline - cost, 6),
            "saved_pct": round(100 * (1 - cost / baseline), 1) if baseline else None,
            "cost_per_successful_task_usd": round(cost / successes, 8) if successes else None,
            "feedback_success_rate": success_rate,
            "avg_confidence": round(sum(confidence) / len(confidence), 3) if confidence else None,
            "avg_llm_calls": round(sum(calls) / len(calls), 2) if calls else None,
            "escalation_rate": round(escalated / n, 3) if n else None,
            "repair_rate": round(repaired / n, 3) if n else None,
            "latency_ms": {"p50": _pct(latencies, 50), "p95": _pct(latencies, 95)},
            "tier_mix": tier_mix, "risk_mix": risk_mix,
        }

    async def timeseries(self, window: str, scope: set[int] | None) -> dict:
        from app.db.repo import BUCKETS, _pct

        window = window if window in BUCKETS else "24h"
        n, width = BUCKETS[window]
        end = datetime.now(UTC)
        start = end - n * width
        rows = await self._traces_since(start, scope)
        payloads = await self._read_trace_payloads(rows)
        buckets = [{"t": (start + i * width).isoformat(), "requests": 0, "cost": 0.0,
                    "baseline": 0.0, "lat": [], "tiers": {}, "cache_hits": 0} for i in range(n)]
        for row in rows:
            trace = _trace_row_dict(row, payloads.get(str(_field(row, "TraceID"))))
            created = _parse_datetime(_field(row, "CreatedAt")) or start
            index = min(n - 1, max(0, int((created - start) / width)))
            bucket = buckets[index]
            tier = _field(row, "FinalTier") or "-"
            bucket["requests"] += 1
            bucket["cost"] += float(trace["shadow_cost_usd"] or 0)
            bucket["baseline"] += float(trace["baseline_cost_usd"] or 0)
            bucket["lat"].append(int(trace["latency_ms"] or 0))
            bucket["tiers"][tier] = bucket["tiers"].get(tier, 0) + 1
            bucket["cache_hits"] += _field(row, "Terminated") == "cache_hit"
        for bucket in buckets:
            latencies = sorted(bucket.pop("lat"))
            bucket["p50_ms"], bucket["p95_ms"] = _pct(latencies, 50), _pct(latencies, 95)
            bucket["cost"], bucket["baseline"] = round(bucket["cost"], 6), round(bucket["baseline"], 6)
        return {"window": window, "bucket_seconds": int(width.total_seconds()), "buckets": buckets}

    async def upsert_experience(self, profile: str, embedder: str, key: str, vector: bytes,
                                outcomes: dict[str, float], source: str) -> None:
        record_key = f"{profile}:{embedder}:{key}"
        vector_text = base64.b64encode(zlib.compress(vector, level=6)).decode("ascii")
        if len(vector_text) > 9_500:
            raise ValueError("Experience embedding exceeds Catalyst Data Store's 10,000-character Text limit")
        labels_text = _payload_encode(outcomes)
        row = (await self._select(EXPERIENCE, [f"RecordKey={_quote(record_key)}"], limit=1))
        values = {"RecordKey": record_key, "Profile": profile[:32], "Embedder": embedder[:80],
                  "ExperienceKey": key[:64], "Vector": vector_text, "Labels": labels_text,
                  "Source": source[:16], "UpdatedAt": _datetime_value(datetime.now(UTC))}
        if row:
            previous = _payload_decode(_field(row[0], "Labels")) or {}
            values["Labels"] = _payload_encode({**previous, **outcomes})
            await self._sync(self._update_sync, EXPERIENCE, int(_field(row[0], "ROWID")), values)
        else:
            await self._sync(self._insert_sync, EXPERIENCE, values)

    async def load_experience(self, profile: str, embedder: str, limit: int = 20_000) -> list[ExperienceRow]:
        where = [f"Profile={_quote(profile[:32])}", f"Embedder={_quote(embedder[:80])}"]
        rows = await self._paged(EXPERIENCE, where, order_by="ROWID ASC", max_rows=limit)
        result = []
        for row in rows:
            vector = zlib.decompress(base64.b64decode(_field(row, "Vector")))
            result.append(ExperienceRow(
                id=int(_field(row, "ROWID")), profile=str(_field(row, "Profile")),
                embedder=str(_field(row, "Embedder")), key=str(_field(row, "ExperienceKey")),
                vector=vector, labels=_payload_decode(_field(row, "Labels")) or {},
                source=str(_field(row, "Source")), updated_at=_parse_datetime(_field(row, "UpdatedAt"))))
        return result

    async def admin_user_metrics(self, since_day: datetime) -> dict:
        """Collect the small account/key/24-hour usage sets used by the console admin page."""
        users = await self.list_users()
        all_keys = await self.list_api_keys()
        active_key_counts: dict[int, int] = {}
        usage: dict[int, tuple[int, datetime | None]] = {}
        recent: dict[int, int] = {}
        user_by_key = {key.id: key.user_id for key in all_keys if key.user_id is not None}
        for key in all_keys:
            if key.user_id is not None and not key.revoked:
                active_key_counts[key.user_id] = active_key_counts.get(key.user_id, 0) + 1
        all_traces = await self._paged(TRACES, order_by="CreatedAt ASC")
        requests_24h = 0
        for row in all_traces:
            key_owner = user_by_key.get(_int_or_none(_field(row, "ApiKeyID")))
            created = _parse_datetime(_field(row, "CreatedAt"))
            if created is not None and created >= since_day:
                requests_24h += 1
                if key_owner is not None:
                    recent[key_owner] = recent.get(key_owner, 0) + 1
            if key_owner is not None:
                count, last = usage.get(key_owner, (0, None))
                if last is None or (created and created > last):
                    last = created
                usage[key_owner] = (count + 1, last)
        return {"users": users, "keys": active_key_counts, "usage": usage,
                "recent": recent, "requests_24h": requests_24h}
