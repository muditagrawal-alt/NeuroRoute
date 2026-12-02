"""Catalyst persistence adapter tests use an in-memory SDK double; no Catalyst account is required."""

import os
import re
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.db.catalyst import (
    _PARTS_MARKER,
    CatalystStore,
    _payload_decode,
    _payload_encode,
    _response_rows,
    _trace_columns,
    _trace_row_dict,
    reset_catalyst_app,
    set_catalyst_app,
)
from app.db.models import ApiKey, SessionRow, User
from app.telemetry.trace import Step, Trace


class FakeTable:
    def __init__(self, database, name):
        self.database = database
        self.name = name

    def insert_row(self, values):
        rowid = self.database.next_id
        self.database.next_id += 1
        row = {"ROWID": str(rowid), **values}
        self.database.rows[self.name][rowid] = row
        return row.copy()

    def update_row(self, values):
        rowid = int(values["ROWID"])
        self.database.rows[self.name][rowid].update(values)
        return self.database.rows[self.name][rowid].copy()

    def delete_row(self, rowid):
        return self.database.rows[self.name].pop(int(rowid), None)

    def get_row(self, rowid):
        return self.database.rows[self.name][int(rowid)].copy()


class FakeZCQL:
    def __init__(self, database):
        self.database = database

    @staticmethod
    def _value(raw):
        raw = raw.strip()
        if raw.startswith("'") and raw.endswith("'"):
            return raw[1:-1].replace("''", "'")
        try:
            return int(raw)
        except ValueError:
            return raw

    def _matches(self, row, condition):
        match = re.fullmatch(r"([A-Za-z0-9_]+)\s+IN\s+\((.*)\)", condition, re.I)
        if match:
            values = {self._value(value) for value in match.group(2).split(",")}
            return str(row.get(match.group(1))) in {str(value) for value in values}
        match = re.fullmatch(r"([A-Za-z0-9_]+)\s+LIKE\s+(.+)", condition, re.I)
        if match:
            pattern = str(self._value(match.group(2)))
            regex = "^" + ".*".join(re.escape(part) for part in pattern.split("*")) + "$"
            return re.search(regex, str(row.get(match.group(1), "")), re.I) is not None
        match = re.fullmatch(r"([A-Za-z0-9_]+)\s*(>=|=)\s*(.+)", condition)
        if not match:
            raise AssertionError(f"FakeZCQL cannot parse condition: {condition}")
        name, op, raw = match.groups()
        actual, expected = row.get(name), self._value(raw)
        if op == "=":
            return str(actual) == str(expected)
        return str(actual) >= str(expected)

    def execute_query(self, query):
        match = re.fullmatch(
            r"SELECT (.+) FROM (\w+)(?: WHERE (.*?))?(?: ORDER BY (.*?))?(?: LIMIT (\d+),(\d+))?",
            query,
            re.I,
        )
        assert match, query
        selection, table, where, order, offset, limit = match.groups()
        offset, limit = int(offset or 0), int(limit) if limit else None
        rows = list(self.database.rows[table].values())
        if where:
            rows = [row for row in rows if all(self._matches(row, clause) for clause in where.split(" AND "))]
        if selection.upper().startswith("COUNT("):
            return [{table: {"TotalCount": len(rows)}}]
        if order:
            for item in reversed(order.split(",")):
                name, direction = item.strip().split()
                rows.sort(key=lambda row: (row.get(name) is None, row.get(name)), reverse=direction.upper() == "DESC")
        rows = rows[offset:offset + limit] if limit is not None else rows[offset:]
        return [{table: row.copy()} for row in rows]


class FakeCatalystApp:
    def __init__(self):
        self.next_id = 1
        self.rows = {table: {} for table in ("NRRecords", "NRTraces", "NRTraceParts", "NRExperience")}
        self.query = FakeZCQL(self)

    def datastore(self):
        return self

    def table(self, name):
        return FakeTable(self, name)

    def zcql(self):
        return self.query


@pytest.fixture
def catalyst_context():
    token = set_catalyst_app(FakeCatalystApp())
    try:
        yield
    finally:
        reset_catalyst_app(token)


def test_compressed_payload_and_zcql_response_parsing():
    payload = {"text": "hello" * 100, "amount": 1.25}
    assert _payload_decode(_payload_encode(payload)) == payload
    assert _response_rows([{"NRRecords": {"ROWID": "7", "RecordType": "User"}}], "NRRecords") == [
        {"ROWID": "7", "RecordType": "User"}
    ]
    assert _response_rows([{"NRRecords": {"TotalCount": 3}}], "NRRecords") == [{"TotalCount": 3}]
    with pytest.raises(RuntimeError, match="corrupt"):
        _payload_decode("not-compressed-data")


def test_user_record_keys_hash_normalized_email():
    assert CatalystStore._record_key("User", "Ada@Example.com") == CatalystStore._record_key(
        "User", "ada@example.com")
    assert CatalystStore._record_key("Session", "abc") == "session:abc"


@pytest.mark.asyncio
async def test_catalyst_middleware_does_not_rewrite_application_errors(monkeypatch):
    import zcatalyst_sdk

    from app.db.catalyst import _current_app
    from app.main import CatalystRequestContextMiddleware

    monkeypatch.setattr(zcatalyst_sdk, "initialize", lambda req: object())

    async def broken_app(scope, receive, send):
        raise RuntimeError("route failure")

    middleware = CatalystRequestContextMiddleware(
        broken_app, SimpleNamespace(catalyst_storage=True))
    app = SimpleNamespace(state=SimpleNamespace(catalyst_storage_ready=True))
    scope = {
        "type": "http", "method": "GET", "path": "/healthz", "raw_path": b"/healthz",
        "query_string": b"", "headers": [], "scheme": "http", "server": ("test", 80),
        "client": ("127.0.0.1", 1), "root_path": "", "http_version": "1.1", "app": app,
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        return None

    with pytest.raises(RuntimeError, match="route failure"):
        await middleware(scope, receive, send)
    assert _current_app.get() is None


@pytest.mark.asyncio
async def test_app_uses_catalyst_storage_for_owner_login_and_restart(settings, fake, monkeypatch):
    import httpx
    import zcatalyst_sdk

    from app.main import create_app
    from app.routing.embeddings import HashingEmbedder

    database = FakeCatalystApp()
    monkeypatch.setattr(zcatalyst_sdk, "initialize", lambda req: database)
    catalyst_settings = settings.model_copy(update={
        "nr_storage_backend": "catalyst", "nr_env": "production",
        "nr_admin_email": "owner@example.com", "nr_admin_password": "owner-password-123",
    })

    async def assert_owner_survives_restart():
        app = create_app(catalyst_settings, caller=fake, embedder=HashingEmbedder())
        async with app.router.lifespan_context(app):
            assert app.state.services.engine is None
            assert isinstance(app.state.services.storage, CatalystStore)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                health = await client.get("/healthz")
                assert health.status_code == 200, health.text
                login = await client.post("/auth/login", json={
                    "email": "owner@example.com", "password": "owner-password-123"})
                assert login.status_code == 200, login.text
                assert (await client.get("/auth/me")).json()["user"]["role"] == "admin"

    await assert_owner_survives_restart()
    await assert_owner_survives_restart()


def test_trace_mapping_keeps_only_query_columns_indexed():
    trace = Trace(id="tr_demo", prompt_preview="short prompt", created_at=1_700_000_000)
    data = trace.to_dict()
    data["owner"] = 10
    indexed = _trace_columns(data)
    assert set(indexed) == {"TraceID", "CreatedAt", "ApiKeyID", "PromptPreview", "FinalTier", "Terminated",
                            "RiskLevel"}
    assert indexed["TraceID"] == "tr_demo" and indexed["ApiKeyID"] == 10
    payload = {**data, "created_at": indexed["CreatedAt"], "api_key_id": 10}
    row = {**indexed, "ROWID": "5"}
    mapped = _trace_row_dict(row, payload)
    assert mapped["id"] == "tr_demo" and mapped["prompt_preview"] == "short prompt"
    assert mapped["api_key_id"] == 10 and mapped["created_at"].startswith("2023-11-14T")


@pytest.mark.asyncio
async def test_account_key_session_and_settings_round_trip(catalyst_context):
    store = CatalystStore()
    await store.validate_schema()

    user = await store.create_user(User(email="ada@example.com", name="Ada", password_hash="scrypt$hash"))
    assert user.id and (await store.get_user(user.id)).email == "ada@example.com"
    assert (await store.get_user_by_email("ADA@EXAMPLE.COM")).id == user.id
    assert await store.count_users() == 1

    key = await store.create_api_key(ApiKey(name="Console", key_hash="a" * 64, prefix="nr_live_abc",
                                           user_id=user.id))
    assert (await store.find_api_key_by_hash("a" * 64)).user_id == user.id
    assert [item.id for item in await store.list_api_keys(user.id, active_only=True)] == [key.id]
    key.revoked = True
    await store.update_api_key(key)
    assert await store.list_api_keys(user.id, active_only=True) == []

    session = SessionRow(token_hash="b" * 64, user_id=user.id,
                         expires_at=datetime.now(UTC) + timedelta(days=1))
    await store.add_session(session)
    assert (await store.find_session("b" * 64)).user_id == user.id
    await store.delete_sessions_for_user(user.id)
    assert await store.find_session("b" * 64) is None

    await store.set_setting("signup_open", False)
    assert await store.get_setting("signup_open", True) is False
    await store.delete_user(user.id)
    assert await store.get_user(user.id) is None


@pytest.mark.asyncio
async def test_trace_chunks_feedback_summary_and_timeseries_round_trip(catalyst_context):
    store = CatalystStore()
    await store.validate_schema()
    trace = Trace(id="tr_chunked", created_at=time.time(), prompt_preview="routing an account request")
    trace.final_tier = "T2"
    trace.initial_tier = "T1"
    trace.terminated = "confidence_met"
    trace.confidence = 0.91
    trace.latency_ms = 321
    trace.shadow_cost_usd = 0.002
    trace.baseline_cost_usd = 0.01
    trace.steps = [Step(kind="completion", provider="groq", tokens_in=8, tokens_out=4,
                        detail={"random": os.urandom(12_000).hex()})]
    await store.save_trace(trace, api_key_id=14)

    records = list(_app_rows(catalyst_context, "NRTraces"))
    assert records[0]["Payload"].startswith(_PARTS_MARKER)  # a versioned pointer to NRTraceParts
    old_blob_id = records[0]["Payload"][len(_PARTS_MARKER):]
    assert {row["TraceID"] for row in _app_rows(catalyst_context, "NRTraceParts")} == {old_blob_id}
    detail = await store.get_trace(trace.id, {14})
    assert detail["steps"][0]["detail"]["random"] == trace.steps[0].detail["random"]
    assert detail["confidence"] == 0.91 and detail["api_key_id"] == 14
    assert await store.set_feedback(trace.id, 5, True, {14})
    updated = await store.get_trace(trace.id, {14})
    assert updated["feedback_correct"] is True
    new_blob_id = records[0]["Payload"][len(_PARTS_MARKER):]
    assert new_blob_id != old_blob_id
    assert {row["TraceID"] for row in _app_rows(catalyst_context, "NRTraceParts")} == {new_blob_id}
    assert await store.get_trace(trace.id, {15}) is None

    summary = await store.summary("1h", {14})
    assert summary["requests"] == 1 and summary["shadow_cost_usd"] == 0.002
    assert summary["baseline_cost_usd"] == 0.01 and summary["feedback_success_rate"] == 1
    chart = await store.timeseries("1h", {14})
    assert sum(bucket["requests"] for bucket in chart["buckets"]) == 1


@pytest.mark.asyncio
async def test_knowledge_documents_survive_updates_and_tombstones(catalyst_context):
    store = CatalystStore()
    await store.validate_schema()
    source = "support-guide.md"
    text = "# Support\n" + os.urandom(9_000).hex()
    await store.save_knowledge_document(source, text)
    assert await store.list_knowledge_documents() == [(source, text)]

    await store.save_knowledge_document(source, "# Updated\nNew retention policy.")
    assert await store.list_knowledge_documents() == [(source, "# Updated\nNew retention policy.")]
    assert await store.delete_knowledge_document(source)
    assert await store.list_knowledge_documents() == [(source, None)]


def _app_rows(catalyst_context, table):
    """Fixture yield is implicit; the context variable is the fake Catalyst app for this test."""
    from app.db.catalyst import _app

    return _app().rows[table].values()
