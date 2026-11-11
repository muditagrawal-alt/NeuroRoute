"""Day-0 check: which providers/models in config/models.yaml actually work with your keys.

Usage (from backend/):  uv run python ../scripts/check_providers.py [--list]
"""

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import openai  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.providers.registry import Registry  # noqa: E402


async def main(list_all: bool) -> None:
    settings = get_settings()
    registry = Registry.load(settings.models_path, settings)
    if not registry.enabled:
        print("No provider keys found. Copy .env.example to .env and add at least GROQ_API_KEY.")
        return
    clients = {
        name: openai.AsyncOpenAI(base_url=cfg.base_url, api_key=settings.key_for(cfg.key_env) or "local",
                                 default_headers=cfg.extra_headers or None, max_retries=0, timeout=30)
        for name, cfg in registry.providers.items() if name in registry.enabled
    }

    listed: dict[str, set[str]] = {}
    for name, client in clients.items():
        try:
            models = [m.id async for m in client.models.list()]
            # Gemini lists "models/gemini-…" but is called with "gemini-…"
            listed[name] = set(models) | {m.removeprefix("models/") for m in models}
            print(f"✓ {name}: {len(models)} models available")
            if list_all:
                for m in sorted(models):
                    print(f"    {m}")
        except Exception as e:
            listed[name] = set()
            print(f"✗ {name}: could not list models ({e.__class__.__name__}: {str(e)[:120]})")

    print("\nTier  Model                                                  Listed  Ping")
    for tier, refs in registry.tiers.items():
        for ref in refs:
            if ref.provider not in clients:
                print(f"{tier:<5} {ref.key:<55} -       (no key)")
                continue
            in_list = "yes" if ref.model in listed.get(ref.provider, set()) else "NO"
            start = time.perf_counter()
            try:
                params = {"max_tokens": 16} if tier != "T3" else {"max_tokens": 64}
                await clients[ref.provider].chat.completions.create(
                    model=ref.model, messages=[{"role": "user", "content": "Reply with OK"}], **params)
                ping = f"ok {int((time.perf_counter() - start) * 1000)} ms"
            except Exception as e:
                ping = f"FAIL {getattr(e, 'status_code', '')} {str(e)[:80]}"
            print(f"{tier:<5} {ref.key:<55} {in_list:<7} {ping}")

    print("\nUpdate backend/config/models.yaml for any FAIL / NO rows (use --list to see model IDs).")


if __name__ == "__main__":
    asyncio.run(main("--list" in sys.argv))
