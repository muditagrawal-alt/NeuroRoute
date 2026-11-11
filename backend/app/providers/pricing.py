from pathlib import Path

import yaml


class Pricing:
    """Shadow cost: what the same tokens would cost on an equivalent paid model."""

    def __init__(self, tiers: dict[str, dict], baseline_tier: str):
        self.tiers = tiers
        self.baseline_tier = baseline_tier

    @classmethod
    def load(cls, path: Path) -> "Pricing":
        raw = yaml.safe_load(path.read_text())
        return cls(raw["tiers"], raw.get("baseline_tier", "T2"))

    def cost(self, tier: str, tokens_in: int, tokens_out: int) -> float:
        p = self.tiers.get(tier)
        if not p:
            return 0.0
        return (tokens_in * p["input"] + tokens_out * p["output"]) / 1_000_000

    def baseline_cost(self, tokens_in: int, tokens_out: int) -> float:
        return self.cost(self.baseline_tier, tokens_in, tokens_out)
