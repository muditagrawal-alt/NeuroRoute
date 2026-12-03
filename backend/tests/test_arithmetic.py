"""Arithmetic audit: exact re-check of the equations in an answer's working. False alarms cost a
repair call, so ambiguous notation must be skipped (None), never flagged."""

import pytest

from app.execution.tools.arithmetic import audit, repair_prompt

CASES = [
    # (text, expected ok)  True = all checked lines right, False = a wrong line, None = nothing checkable
    ("Summing: $204 + $160 + $330 = $634.\nAnswer: 634", False),
    ("$2 \\text{ dozen} \\times \\$80/\\text{dozen} = \\$160$ and $\\$204 + \\$160 + \\$330 = \\$694$", True),
    ("- 3 * 68 = 204\n- 2 × 80 = 160\n1. 6 x 55 = 330", True),
    ("Donuts - 3 * 68 = 204", True),
    ("Donuts (3 × 68 = 204)", True),
    ("50 - 20 = 30 - 5 = 25", True),  # sloppy chaining: "= 30, then - 5"
    ("23 + 8 - 2 = 30 - 2 = 28", False),
    ("120 / 50 = 3 trips", True),  # rounding up to whole trips is allowed
    ("10/3 = 3.33", True),
    ("1/2 = 50%", None),
    ("2x + 3 = 11, so x = 4, check 2(4) + 3 = 11", True),
    ("Speed = 72 km/h * 2.5 h = 180 km", None),
    ("1,000 * 3 = 3,000", True),
    ("\\frac{3}{4} \\times 100 = 75", True),
    ("2^10 = 1024", True),
    ("**Total:** 12 * 3 = **36**", True),
    ("x2 + 3 = 5", None),
    ("```python\nx = 3 * 4  # 13\n```", None),
    ("$80 + \\text{Bought} - 220 = 23$", None),  # a named quantity, not a missing term
    ("\\$90 - \\$200 + \\$45 = -\\$65 + \\$45 = -\\$20", True),
    ("It costs 12 \\cdot 3 = 35 dollars", False),
    ("The capital of France is Paris.", None),
    # LaTeX thin/negative spacing around thousands commas (e.g. gpt-oss / reasoning output)
    ("12345 * 6789 = 83,\\!810,\\!205; 83,\\!810,\\!205 - 4321 = 83,\\!805,\\!884", True),
    ("12,345,\\!678 + 1 = 12,345,\\!679", True),
    ("83\\,810\\,205 - 4\\,321 = 83\\,805\\,884", True),
    ("12345 * 6789 = 83{,}810{,}205; 83{,}810{,}205 - 4{,}321 = 83{,}805{,}884", True),
    ("86{,}415 \\times 100 = 8{,}641{,}500", True),
    ("12345 * 6789 = 83,\\ 810,\\ 205", True),
    ("12345 * 6789 - 4321 = 83,\\!805,\\!880", False),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_audit(text, expected):
    assert audit(text).ok is expected


def test_repair_prompt_lists_exact_values():
    a = audit("Total = 204 + 160 + 330 = 634")
    assert a.n_errors == 1 and a.errors[0].exact == "694"
    assert "204 + 160 + 330 = 694 (not 634)" in repair_prompt(a)
