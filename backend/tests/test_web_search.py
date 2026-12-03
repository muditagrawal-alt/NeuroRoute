"""Unit tests for web_search normalization, DDGS filtering, and open JSON API fallbacks."""

import builtins
import json
import sys
import types

import httpx

from app.execution.tools import web_search


def test_normalize_ddgs_drops_tracking_urls_when_http_exists():
    raw = [
        {"title": "Ad redirect", "href": "/clev?event=Sp_x9", "body": "tracking link"},
        {"title": "Official Docs", "href": "https://example.org/docs", "body": "Real content"},
        {"title": "Official Docs", "href": "https://example.org/docs", "body": "Duplicate"},
        {"title": "", "href": "https://example.org/empty", "body": ""},
    ]
    out = web_search._normalize_ddgs(raw, k=5)
    assert out == [{"title": "Official Docs", "url": "https://example.org/docs", "snippet": "Real content"}]


async def test_search_uses_ddgs_when_available(monkeypatch):
    class FakeDDGS:
        def __init__(self, timeout=6):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def text(self, query, max_results=10):
            return [
                {"title": "Result A", "href": "https://a.example/page", "body": "Snippet A"},
                {"title": "Track", "href": "/clev?foo=bar", "body": "Should be filtered"},
            ]

    fake_mod = types.SimpleNamespace(DDGS=FakeDDGS)
    monkeypatch.setitem(sys.modules, "ddgs", fake_mod)
    res = await web_search.search("latest release", k=3)
    assert res == [{"title": "Result A", "url": "https://a.example/page", "snippet": "Snippet A"}]


async def test_search_falls_back_to_open_apis_when_ddgs_fails(monkeypatch):
    class BrokenDDGS:
        def __init__(self, timeout=6):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def text(self, query, max_results=10):
            raise RuntimeError("No results found.")

    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=BrokenDDGS))

    def handler(request: httpx.Request) -> httpx.Response:
        if "api.duckduckgo.com" in str(request.url):
            assert request.url.params["q"] == "Super Bowl LX winner 2026"
            return httpx.Response(200, text=json.dumps({
                "Heading": "Super Bowl LX",
                "AbstractText": "Super Bowl LX took place on February 8, 2026.",
                "AbstractURL": "https://en.wikipedia.org/wiki/Super_Bowl_LX",
            }))
        if "en.wikipedia.org" in str(request.url):
            return httpx.Response(200, text=json.dumps({
                "query": {"pages": {
                    "1": {
                        "index": 1,
                        "title": "Super Bowl LX",
                        "fullurl": "https://en.wikipedia.org/wiki/Super_Bowl_LX",
                        "extract": "Super Bowl LX duplicate summary.",
                    },
                    "2": {
                        "index": 2,
                        "title": "MacOS version history",
                        "fullurl": "https://en.wikipedia.org/wiki/MacOS_version_history",
                        "extract": "Irrelevant page filtered by relevance check.",
                    },
                    "3": {
                        "index": 3,
                        "title": "Super Bowl LX halftime show",
                        "fullurl": "https://en.wikipedia.org/wiki/Super_Bowl_LX_halftime_show",
                        "extract": "Halftime show\n  featured performers for Super Bowl LX.",
                    },
                }}
            }))
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    orig_client = httpx.AsyncClient
    monkeypatch.setattr(web_search.httpx, "AsyncClient", lambda **kw: orig_client(transport=transport, **kw))

    res = await web_search.search("Search the web for Super Bowl LX winner 2026?", k=3)
    assert len(res) == 2
    assert res[0]["url"] == "https://en.wikipedia.org/wiki/Super_Bowl_LX"
    assert res[1] == {
        "title": "Super Bowl LX halftime show",
        "url": "https://en.wikipedia.org/wiki/Super_Bowl_LX_halftime_show",
        "snippet": "Halftime show featured performers for Super Bowl LX.",
    }


async def test_search_handles_missing_ddgs_and_network_errors(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "ddgs":
            raise ImportError("no ddgs")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr(
        web_search.httpx,
        "AsyncClient",
        lambda **kw: httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(503)), **kw
        ),
    )
    assert await web_search.search("anything", k=3) == []
