import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.core.config import Settings

# Tiers that form the escalation ladder, cheapest first.
LADDER = ["T0", "T1", "T2", "T3"]


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    key_env: str | None = None
    extra_headers: dict[str, str] = field(default_factory=dict, hash=False)
    # Local servers (Ollama, vLLM, llama.cpp) need no key; they are enabled whenever configured.
    requires_key: bool = True
    # Provider returns token logprobs on chat completions (used as a free confidence signal).
    logprobs: bool = False
    local: bool = False


@dataclass(frozen=True)
class ModelRef:
    tier: str
    provider: str
    model: str
    rpm: int | None = None
    rpd: int | None = None
    tpm: int | None = None  # tokens per minute (Groq's binding free-tier limit)
    # Give up on this model after this many seconds and fail over (free tiers sometimes stall for 30 s+).
    timeout_s: float | None = None
    params: dict = field(default_factory=dict, hash=False, compare=False)
    modalities: tuple[str, ...] = ("text",)

    @property
    def key(self) -> str:
        return f"{self.provider}/{self.model}"


_VAR = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")


def expand(value: str, settings: Settings) -> str:
    """`${OLLAMA_BASE_URL:-http://localhost:11434}/v1` → settings field, else env var, else default."""
    return _VAR.sub(lambda m: str(getattr(settings, m[1].lower(), "") or os.environ.get(m[1], "") or m[2] or ""),
                    value)


class Registry:
    def __init__(self, providers: dict[str, ProviderConfig], tiers: dict[str, list[ModelRef]],
                 enabled: set[str]):
        self.providers = providers
        self.tiers = tiers
        self.enabled = enabled

    @classmethod
    def load(cls, path: Path, settings: Settings) -> "Registry":
        raw = yaml.safe_load(path.read_text())
        providers = {
            name: ProviderConfig(name=name, base_url=expand(p["base_url"], settings), key_env=p.get("key_env"),
                                 extra_headers=p.get("extra_headers") or {},
                                 requires_key=p.get("requires_key", True), logprobs=p.get("logprobs", False),
                                 local=p.get("local", False))
            for name, p in raw["providers"].items()
        }
        tiers = {
            tier: [ModelRef(tier=tier, provider=m["provider"], model=m["model"], rpm=m.get("rpm"),
                            rpd=m.get("rpd"), tpm=m.get("tpm"), timeout_s=m.get("timeout_s"),
                            params=m.get("params") or {},
                            modalities=tuple(m.get("modalities", ["text", "image"] if tier == "V" else ["text"])))
                    for m in models]
            for tier, models in raw["tiers"].items()
        }
        enabled = {name for name, p in providers.items()
                   if not p.requires_key or (p.key_env and settings.key_for(p.key_env))}
        return cls(providers, tiers, enabled)

    def candidates(self, tier: str, required_modalities: set[str] | None = None,
                   exclude_family: str | None = None) -> list[ModelRef]:
        return [m for m in self.tiers.get(tier, []) if m.provider in self.enabled
                and (required_modalities is None or required_modalities.issubset(m.modalities))
                and (exclude_family is None or model_family(m.model) != exclude_family)]

    def has_tier(self, tier: str, required_modalities: set[str] | None = None) -> bool:
        return bool(self.candidates(tier, required_modalities))

    def with_keys(self, provider_keys: dict[str, str]) -> "Registry":
        """Return a request-scoped view enabling only providers present in `provider_keys`."""
        allowed = {p for p, k in provider_keys.items() if k and p in self.providers}
        return Registry(self.providers, self.tiers, allowed)


def model_family(model: str) -> str:
    """Stable family key used to keep answer verification independent across provider aliases."""
    name = model.lower().rsplit("/", 1)[-1]
    for family in ("gemini", "qwen", "gemma", "nemotron", "gpt-oss", "llama", "deepseek"):
        if name.startswith(family):
            return family
    return name.split(":", 1)[0].split("-", 1)[0]
