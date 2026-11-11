"""Chooses how to escalate when confidence is below threshold: add the missing capability
(retrieval, web search) the verifier points at, and/or move up the tier ladder. Arithmetic slips are
repaired at the same tier before this runs (see orchestrator); a remaining math_error moves up a tier."""

from dataclasses import dataclass, field

from app.providers.registry import LADDER


@dataclass
class Escalation:
    new_tier: str
    add_context: list[str] = field(default_factory=list)
    reason: str = ""


def next_action(tier: str, context: list[str], issues: list[str], *, doc_similarity: float,
                rag_floor: float, web_enabled: bool, available_tiers: set[str]) -> Escalation | None:
    add: list[str] = []
    issue_set = set(issues)
    if issue_set & {"missing_facts", "hallucination"}:
        if "retrieve" not in context and doc_similarity >= rag_floor:
            add.append("retrieve")
        elif "web_search" not in context and web_enabled:
            add.append("web_search")

    new_tier = tier
    # Missing facts fixed by adding retrieval/search don't need a bigger model as well.
    only_facts = bool(add) and bool(issue_set) and issue_set <= {"missing_facts", "hallucination"}
    if tier in LADDER and not only_facts:
        for t in LADDER[LADDER.index(tier) + 1:]:
            if t in available_tiers:
                new_tier = t
                break
    if new_tier == tier and not add:
        return None
    return Escalation(new_tier=new_tier, add_context=add)


def value_of_computation(current_conf: float, p_next: float, relative_cost: float, lam: float) -> float:
    """Expected accuracy gain from the next action minus its cost, both on a 0–1 scale.

    relative_cost is the next attempt's shadow cost divided by the cost of the most expensive tier
    for the same tokens. λ (from the preset; 0 for high-risk requests) converts cost into accuracy
    units. A value ≤ 0 means "more compute is not worth it here" and the loop stops.
    """
    return round((p_next - current_conf) - lam * relative_cost, 4)
