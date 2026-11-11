"""Free web search via DuckDuckGo (`ddgs` package). Returns [] if unavailable."""

import asyncio
import logging

log = logging.getLogger(__name__)


async def search(query: str, k: int = 5) -> list[dict]:
    try:
        from ddgs import DDGS
    except ImportError:
        log.info("ddgs not installed; web search disabled")
        return []

    def _run():
        with DDGS() as ddgs:
            return list(ddgs.text(query, max_results=k))

    try:
        results = await asyncio.wait_for(asyncio.to_thread(_run), timeout=8)
    except Exception as e:
        log.warning("web search failed: %s", e)
        return []
    return [{"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
            for r in results]
