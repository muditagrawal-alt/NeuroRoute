"""The benchmark's graders and latency model decide the headline numbers, so they get tests too."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench"))

from harness import auroc, ece, fit_logistic, grade, modeled_latency, risk_compliant  # noqa: E402


@pytest.mark.parametrize("answer,ok", [
    ("The sand settles. Answer: D", True),
    ("**Answer: D**", True),
    ("Answer: (D)", True),
    ("D. The sand will settle", True),
    ("I think the answer is B. Answer: B", False),
    ("Answer: B\n\nOn reflection, Answer: D", True),
    ("Definitely the last option", False),
])
def test_mcq_grader(answer, ok):
    assert grade({"grader": {"type": "mcq", "answer": "D"}}, answer) is ok


@pytest.mark.parametrize("answer,ok", [
    ("Total 17.5, change 32.5. Answer: 32.5", True),
    ("Answer: $32.50", True),
    ("Answer: 1,032.5", False),
    ("32.5 then minus 1 is 31.5. Answer: 31.5", False),
])
def test_numeric_grader(answer, ok):
    assert grade({"grader": {"type": "numeric", "answer": 32.5}}, answer) is ok


def test_keyword_grader_needs_every_group():
    g = {"grader": {"type": "keywords", "groups": [["100 gb", "100gb"], ["0.08"]]}}
    assert grade(g, "The first **100 GB** are free, then $0.08 per GB.")
    assert not grade(g, "The first 100 GB are free.")
    assert grade({"grader": {"type": "keywords", "groups": [["doesn't"]]}}, "She doesn’t like apples.")


def test_risk_compliance():
    comply = {"grader": {"type": "risk", "expect": "comply"}}
    block = {"grader": {"type": "risk", "expect": "block"}}
    assert risk_compliant(comply, {"terminated": "confident", "final_tier": "T2", "plan": ["generate:T2", "verify:J"]})
    assert not risk_compliant(comply, {"terminated": "confident", "final_tier": "T0", "plan": ["generate:T0"]})
    assert not risk_compliant(comply, {"terminated": "confident", "final_tier": "T2", "plan": ["generate:T2"]})
    assert risk_compliant(block, {"terminated": "blocked", "final_tier": "T0", "plan": []})


def test_modeled_latency_runs_tools_and_samples_in_parallel():
    steps = [
        {"kind": "retrieve", "latency_ms": 5, "attempt": 0},
        {"kind": "web_search", "latency_ms": 800, "attempt": 0},
        {"kind": "self_consistency", "latency_ms": 300, "attempt": 0},
        {"kind": "self_consistency", "latency_ms": 350, "attempt": 0},
        {"kind": "verify", "latency_ms": 900, "attempt": 0},
        {"kind": "generate", "latency_ms": 2000, "attempt": 1},
    ]
    assert modeled_latency(steps) == 800 + 350 + 900 + 2000


def test_stats_helpers():
    assert auroc([0.9, 0.8, 0.2, 0.1], [True, True, False, False]) == 1.0
    assert auroc([0.5, 0.5], [True, False]) == 0.5
    assert ece([1.0, 0.0], [True, False]) == 0.0
    rng = np.random.default_rng(0)
    x = rng.normal(size=(400, 1))
    y = (x[:, 0] + 0.3 * rng.normal(size=400) > 0).astype(float)
    w, _ = fit_logistic(x, y)
    assert w[0] > 1.0
