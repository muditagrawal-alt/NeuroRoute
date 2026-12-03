"""Free web search via DuckDuckGo (`ddgs`) with open public JSON API fallbacks. Returns [] if unavailable."""

import asyncio
import logging
import re

import httpx

log = logging.getLogger(__name__)

_FILLER_RE = re.compile(
    r"^(?:please\s+)?(?:search\s+(?:the\s+web\s+)?for|look\s+up|find\s+(?:out\s+)?|"
    r"check\s+(?:online\s+)?for)\s+",
    re.I,
)
_STOP = frozenset(
    "a an the is are was were be been am do does did can could would should will may might "
    "i you we they me my your of to in on for with at by from as and or but if what which "
    "who whom whose when where why how please tell show give explain summarize summary "
    "quick brief short latest current recent today now right search web look find check online".split()
)
_USER_AGENT = "NeuroRoute/0.1 (+https://github.com/neuroroute)"


def _clean_query(query: str) -> str:
    return _FILLER_RE.sub("", query.strip()).strip(" ?.!") or query.strip()


def _wiki_terms(query: str) -> list[str]:
    words = [w for w in re.findall(r"[A-Za-z0-9.+-]+", query) if w.lower() not in _STOP and len(w) > 1]
    return words[:7]


def _relevant(title: str, snippet: str, terms: list[str]) -> bool:
    if not terms:
        return True
    hay = f"{title} {snippet}".lower()
    # Require at least one proper/numeric anchor term (or >=2 general terms) so generic words don't pull noise.
    anchors = [t for t in terms if any(c.isupper() or c.isdigit() for c in t)]
    if anchors and any(a.lower() in hay for a in anchors):
        return True
    return sum(1 for t in terms if t.lower() in hay) >= min(2, len(terms))


def _dedup(rows: list[dict], k: int) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        key = (row["url"] or row["title"] or row["snippet"]).lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(row)
        if len(out) >= k:
            break
    return out


def _normalize_ddgs(results: list[dict], k: int) -> list[dict]:
    """Filter tracking/relative URLs and empty entries; keep valid HTTP(S) results first."""
    clean_http: list[dict] = []
    fallback: list[dict] = []
    for r in results:
        title = (r.get("title") or "").strip()
        snippet = (r.get("body") or "").strip()
        href = (r.get("href") or "").strip()
        if not title and not snippet:
            continue
        is_http = href.startswith(("http://", "https://"))
        row = {"title": title, "url": href if is_http else "", "snippet": snippet}
        (clean_http if is_http else fallback).append(row)
    return _dedup(clean_http or fallback, k)


async def _open_api_fallback(query: str, k: int) -> list[dict]:
    """Use unauthenticated official JSON APIs when scraper backends are rate-limited (e.g. cloud VMs)."""
    q = _clean_query(query)
    if not q:
        return []
    terms = _wiki_terms(q)
    wiki_q = " ".join(terms) or q
    out: list[dict] = []
    try:
        async with httpx.AsyncClient(timeout=5.0, headers={"User-Agent": _USER_AGENT}) as client:
            ddg_resp, wiki_resp = await asyncio.gather(
                client.get("https://api.duckduckgo.com/",
                           params={"q": q, "format": "json", "no_html": "1", "skip_disambig": "1"}),
                client.get("https://en.wikipedia.org/w/api.php",
                           params={"action": "query", "generator": "search", "gsrsearch": wiki_q,
                                   "gsrlimit": k, "prop": "extracts|info", "exintro": 1,
                                   "explaintext": 1, "exchars": 900, "inprop": "url",
                                   "format": "json", "utf8": 1}),
                return_exceptions=True,
            )
            if isinstance(ddg_resp, httpx.Response) and ddg_resp.status_code == 200:
                d = ddg_resp.json()
                snippet = (d.get("AbstractText") or d.get("Answer") or "").strip()
                if snippet:
                    out.append({"title": d.get("Heading") or q,
                                "url": d.get("AbstractURL") or "",
                                "snippet": snippet})
            if isinstance(wiki_resp, httpx.Response) and wiki_resp.status_code == 200:
                pages = list((wiki_resp.json().get("query", {}).get("pages") or {}).values())
                pages.sort(key=lambda p: p.get("index", 99))
                for page in pages:
                    title = (page.get("title") or "").strip()
                    snippet = " ".join((page.get("extract") or "").split())
                    if not snippet or not _relevant(title, snippet, terms):
                        continue
                    out.append({"title": title, "url": page.get("fullurl") or "", "snippet": snippet})
    except Exception as e:
        log.warning("open API web search fallback failed: %s", e)
    return _dedup(out, k)


async def search(query: str, k: int = 5) -> list[dict]:
    if k <= 0 or not query.strip():
        return []
    results: list[dict] = []
    try:
        from ddgs import DDGS

        def _run():
            with DDGS(timeout=6) as ddgs:
                return list(ddgs.text(query, max_results=max(k * 2, 10)))

        raw = await asyncio.wait_for(asyncio.to_thread(_run), timeout=8)
        results = _normalize_ddgs(raw, k)
    except ImportError:
        log.info("ddgs not installed; trying open API web search fallback")
    except Exception as e:
        log.warning("ddgs web search failed (%s); trying open API fallback", e)

    if results:
        return results
    return await _open_api_fallback(query, k)
