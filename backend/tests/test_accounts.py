"""Console accounts: sign-up, sessions, self-service keys, and that each account only sees its own traffic."""

import httpx

from app.core.passwords import hash_password, verify_password
from tests.test_deploy import body, make_client


def anon(c) -> httpx.AsyncClient:
    """A browser with its own cookie jar and no API key."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=c.app), base_url="http://test")


async def signup(client, email, password="correct horse 1"):
    r = await client.post("/auth/signup", json={"email": email, "password": password, "name": "Test"})
    assert r.status_code == 201, r.text
    return r.json()["user"]


def test_password_hashing_round_trip():
    h = hash_password("s3cret-pass")
    assert h.startswith("scrypt$") and "s3cret-pass" not in h
    assert verify_password("s3cret-pass", h) and not verify_password("wrong", h)
    assert not verify_password("anything", None) and not verify_password("x", "garbage")


async def test_signup_login_logout(settings):
    async with make_client(settings) as c, anon(c) as a:
        assert (await a.get("/auth/me")).status_code == 401
        user = await signup(a, "Ada@Example.com")
        assert user["email"] == "ada@example.com" and user["role"] == "admin"  # first account is the admin
        cookie = a.cookies.get("nr_session")
        assert cookie and (await a.get("/auth/me")).json()["user"]["email"] == "ada@example.com"
        assert (await a.post("/auth/signup", json={"email": "ada@example.com", "password": "another pass"})
                ).status_code == 409
        assert (await a.post("/auth/signup", json={"email": "bad", "password": "long enough"})).status_code == 422
        assert (await a.post("/auth/signup", json={"email": "b@x.io", "password": "short"})).status_code == 422
        await a.post("/auth/logout")
        a.cookies.clear()
        a.cookies.set("nr_session", cookie)  # a stolen cookie is useless after sign-out
        assert (await a.get("/auth/me")).status_code == 401
        a.cookies.clear()
        assert (await a.post("/auth/login", json={"email": "ada@example.com", "password": "nope nope"})
                ).status_code == 401
        r = await a.post("/auth/login", json={"email": "ADA@example.com", "password": "correct horse 1"})
        assert r.status_code == 200 and (await a.get("/auth/me")).status_code == 200


async def test_signup_can_be_disabled_and_logins_are_throttled(settings):
    closed = settings.model_copy(update={"nr_allow_signup": False})
    async with make_client(closed) as c, anon(c) as a:
        assert (await a.post("/auth/signup", json={"email": "a@b.co", "password": "long enough"})).status_code == 403
        codes = [(await a.post("/auth/login", json={"email": "a@b.co", "password": "x"})).status_code
                 for _ in range(12)]
        assert codes[0] == 401 and codes[-1] == 429


async def test_session_runs_requests_and_keys_are_self_service(settings):
    async with make_client(settings) as c, anon(c) as a:
        await signup(a, "admin@x.io")
    async with make_client(settings) as c, anon(c) as a:
        await signup(a, "dev@x.io")
        r = await a.post("/v1/chat/completions", json=body(neuroroute={"cache": False}))
        assert r.status_code == 200  # the session cookie is enough for the console
        keys = (await a.get("/v1/keys")).json()["data"]
        assert [k["name"] for k in keys] == ["Console"]
        assert (await a.delete(f"/v1/keys/{keys[0]['id']}")).status_code == 409
        made = (await a.post("/v1/keys", json={"name": "ci"})).json()
        assert made["key"].startswith("nr_live_") and made["prefix"] == made["key"][:12]
        bearer = {"Authorization": f"Bearer {made['key']}"}
        async with anon(c) as api:
            assert (await api.post("/v1/chat/completions", json=body("Rephrase: hello there"), headers=bearer)
                    ).status_code == 200
            assert (await a.delete(f"/v1/keys/{made['id']}")).status_code == 200
            assert (await api.get("/v1/traces", headers=bearer)).status_code == 401  # revoked


async def test_accounts_only_see_their_own_traffic(settings):
    async with make_client(settings) as c, anon(c) as admin, anon(c) as alice, anon(c) as bob:
        await signup(admin, "root@x.io")
        await signup(alice, "alice@x.io")
        await signup(bob, "bob@x.io")
        r = await alice.post("/v1/chat/completions", json=body("Rephrase: alice private note",
                                                                neuroroute={"cache": False}))
        tid = r.json()["neuroroute"]["trace_id"]
        mine = (await alice.get("/v1/traces")).json()
        assert mine["total"] == 1 and mine["data"][0]["id"] == tid
        assert (await bob.get("/v1/traces")).json()["total"] == 0
        assert (await bob.get(f"/v1/traces/{tid}")).status_code == 404
        assert (await bob.post("/v1/feedback", json={"trace_id": tid, "correct": False})).status_code == 404
        assert (await bob.get("/v1/stats/summary")).json()["requests"] == 0
        assert (await alice.get("/v1/stats/summary")).json()["requests"] == 1
        assert sum(b["requests"] for b in (await alice.get("/v1/stats/timeseries")).json()["buckets"]) == 1
        assert (await admin.get("/v1/traces")).json()["total"] == 1  # the admin sees all traffic
        assert (await alice.post("/v1/feedback", json={"trace_id": tid, "correct": True})).json()["memory_updated"]
        assert (await alice.get("/v1/traces", params={"q": "private"})).json()["total"] == 1
        assert (await alice.get("/v1/traces", params={"tier": "T3"})).json()["total"] == 0


async def test_live_events_carry_their_owner(settings):
    async with make_client(settings) as c, anon(c) as a:
        await signup(a, "root@x.io")
        q = c.app.state.services.events.subscribe()
        await a.post("/v1/chat/completions", json=body(neuroroute={"cache": False, "client_ref": "r1"}))
        key_id = (await a.get("/v1/keys")).json()["data"][0]["id"]
        events = [q.get_nowait() for _ in range(q.qsize())]
        assert events and all(e["owner"] == key_id for e in events)


async def test_account_rate_limit(settings):
    limited = settings.model_copy(update={"user_rpm": 2})
    async with make_client(limited) as c, anon(c) as admin, anon(c) as a:
        await signup(admin, "root@x.io")
        await signup(a, "dev@x.io")
        codes = [(await a.post("/v1/chat/completions", json=body(neuroroute={"cache": False}))).status_code
                 for _ in range(3)]
        assert codes == [200, 200, 429]


async def test_timestamps_carry_utc_offset_and_session_endpoint_never_errors(settings):
    async with make_client(settings) as c, anon(c) as a:
        assert (await a.get("/auth/session")).json()["user"] is None
        user = await signup(a, "root@x.io")
        assert user["created_at"].endswith("+00:00")
        assert (await a.get("/auth/session")).json()["user"]["email"] == "root@x.io"
        await a.post("/v1/chat/completions", json=body(neuroroute={"cache": False}))
        row = (await a.get("/v1/traces")).json()["data"][0]
        assert row["created_at"].endswith("+00:00")  # browsers would otherwise read it as local time
        assert "secure" not in (await a.post("/auth/login", json={
            "email": "root@x.io", "password": "correct horse 1"})).headers["set-cookie"].lower()


async def test_databases_from_before_accounts_are_upgraded_on_start(settings, tmp_path):
    import sqlite3

    db = tmp_path / "old.db"
    con = sqlite3.connect(db)  # the api_keys table as the first release created it
    con.execute("CREATE TABLE api_keys (id INTEGER PRIMARY KEY, name VARCHAR(100), key_hash VARCHAR(64) UNIQUE, "
                "prefix VARCHAR(16), created_at DATETIME, revoked BOOLEAN)")
    con.commit()
    con.close()
    old = settings.model_copy(update={"database_url": f"sqlite+aiosqlite:///{db}"})
    async with make_client(old) as c, anon(c) as a:
        await signup(a, "root@x.io")
        assert (await a.post("/v1/keys", json={"name": "ci"})).status_code == 201
