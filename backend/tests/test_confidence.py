"""Confidence signals, the calibrated combiner, targeted escalation and the value-of-computation stop rule."""

import pytest

from app.execution import confidence
from app.execution.escalation import next_action, value_of_computation


def test_confidence_helpers():
    assert confidence.heuristic_score("", "stop", 0.1)[0] == 0
    assert confidence.heuristic_score("I'm not sure, maybe 4", "stop", 0.1)[0] < 1
    frac, idx = confidence.agreement(["The answer is 12", "It is 12.", "Answer: 13"])
    assert frac == pytest.approx(2 / 3) and idx == 0
    v = confidence.parse_verdict('noise {"score": 0.3, "issues": ["math_error", "bogus"], "note": "x"}')
    assert v.score == 0.3 and v.issues == ["math_error"]
    assert confidence.parse_verdict("garbage").score == 0.5
    assert confidence.normalize_answer("Answer: 10") == "10"
    assert confidence.normalize_answer("Answer: 100") == "100"
    assert confidence.normalize_answer("Answer: 10.0") == "10"
    assert confidence.agreement(["Answer: 10", "Answer: 100", "Answer: 100"])[1] == 1


def test_final_number_and_arithmetic_signal():
    assert confidence.final_number("so 3 + 4 = 7. Answer: 1,250.5") == 1250.5
    ok = confidence.combine(1.0, 0.8, None, None, arith=True)
    none = confidence.combine(1.0, 0.8, None, None, arith=None)
    bad = confidence.combine(1.0, 0.8, None, None, arith=False)
    assert ok > none > bad and bad <= 0.4


def test_calibrated_model_is_used_when_present():
    model = confidence.ConfidenceModel({"verifier": 6.0, "has_verifier": 0.0}, -3.0)
    hi = confidence.combine(1.0, 0.5, None, confidence.Verdict(0.95), None, None, model)
    lo = confidence.combine(1.0, 0.5, None, confidence.Verdict(0.1), None, None, model)
    assert hi > 0.9 > 0.1 > lo
    assert confidence.combine(0.0, 0.5, None, confidence.Verdict(0.95), None, None, model) == 0.0


def test_escalation_paths():
    tiers = {"T0", "T1", "T2", "T3"}
    e = next_action("T1", [], ["math_error"], doc_similarity=0, rag_floor=0.2, web_enabled=False,
                    available_tiers=tiers)
    assert e.new_tier == "T2" and e.add_context == []
    e = next_action("T1", [], ["missing_facts"], doc_similarity=0.5, rag_floor=0.2, web_enabled=False,
                    available_tiers=tiers)
    assert e.new_tier == "T1" and e.add_context == ["retrieve"]
    assert next_action("T3", ["retrieve"], [], doc_similarity=0, rag_floor=0.2, web_enabled=False,
                       available_tiers=tiers) is None


def test_value_of_computation():
    assert value_of_computation(0.3, 0.9, 0.2, 0.2) > 0          # big expected gain, cheap → escalate
    assert value_of_computation(0.7, 0.8, 1.0, 0.5) < 0          # small gain, expensive → stop
    assert value_of_computation(0.7, 0.8, 1.0, 0.0) > 0          # high-risk (λ=0): cost doesn't matter


def test_models_without_token_probabilities_are_verified_sooner():
    import numpy as np

    from app.routing.estimator import Estimate
    from app.routing.features import Features
    from app.routing.planner import build_plan
    from app.routing.policy import RouteOptions
    from app.routing.risk import RiskAssessment

    f = Features(text="q", prompt_tokens=5, n_turns=1, has_image=False, has_audio=False,
                 has_code=False, math_score=0.0,
                 reasoning_hits=0, simple_hits=0, multi_step=False, needs_fresh=False, doc_similarity=0.0,
                 embedding=np.zeros(4))
    est = Estimate(0.1, "T0", {"T0": 0.9, "T1": 0.95, "T2": 0.97, "T3": 0.99}, "memory", [])
    kw = dict(rag_threshold=0.7, web_enabled=False, default_threshold=0.75, default_max_escalations=2,
              max_llm_calls=8)
    assert not build_plan(f, est, RiskAssessment(), "auto", RouteOptions(), **kw, logprob_tiers={"T0"}).verify
    assert build_plan(f, est, RiskAssessment(), "auto", RouteOptions(), **kw, logprob_tiers=set()).verify
