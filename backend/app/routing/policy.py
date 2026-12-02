"""Presets and request-level SLA options (the `neuroroute` extension field)."""

from typing import Literal

from pydantic import BaseModel, Field


class RouteOptions(BaseModel):
    quality_floor: float | None = Field(None, ge=0, le=1, description="Minimum confidence to accept")
    max_cost_usd: float | None = Field(None, ge=0, description="Shadow-cost budget for this request")
    max_latency_ms: int | None = Field(None, ge=100)
    max_escalations: int | None = Field(None, ge=0, le=4)
    force_tier: Literal["T0", "T1", "T2", "T3", "V"] | None = None
    # Force verification on/off (a risk-mandated verification can't be switched off), override the
    # planner's context tools (e.g. [] for a plain model call, or ["retrieve"]), and turn the exact
    # arithmetic check of the answer's working on/off.
    verify: bool | None = None
    context: list[str] | None = None
    arith_check: bool | None = None
    return_trace: bool = True
    cache: bool = True
    # Opaque id echoed in live step events so a UI can follow its own request as it runs.
    client_ref: str | None = Field(None, max_length=64)


PRESETS = {
    # target: start at the cheapest tier whose estimated P(correct) reaches it.
    # tier_shift: extra move up/down the ladder.  verify: always | adaptive | risk_only.
    # lam: weight of (relative) cost against expected accuracy gain in the escalation rule.
    "eco": {"target": 0.7, "conf_threshold": 0.6, "tier_shift": 0, "verify": "risk_only", "max_escalations": 1,
            "lam": 0.5},
    "auto": {"target": 0.8, "conf_threshold": 0.75, "tier_shift": 0, "verify": "adaptive", "max_escalations": 2,
             "lam": 0.2},
    "quality": {"target": 0.9, "conf_threshold": 0.85, "tier_shift": 0, "verify": "always", "max_escalations": 3,
                "lam": 0.05},
}


def preset_for(model: str) -> str:
    name = model.split("/", 1)[-1] if model.startswith("neuroroute/") else "auto"
    return name if name in PRESETS else "auto"
