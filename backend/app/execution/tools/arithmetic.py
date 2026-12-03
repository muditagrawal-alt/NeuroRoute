"""Arithmetic audit: recompute every equation the answering model wrote, exactly.

Earlier versions pre-computed numbers with a small model and told the answering model to trust them.
The benchmark showed that hurts: when the small model misreads the problem, its exact-but-wrong
numbers become a confidently wrong answer (gsm8k accuracy fell from 88 % to 72 % at T2).

Now the answering model reasons as usual, and afterwards each "expression = result" in its working is
re-evaluated with exact rational arithmetic. No model call is made, and the check takes microseconds.
If a line is wrong, the orchestrator asks the same tier for one repair and gives it the exact values.

The parser is deliberately conservative: anything ambiguous (units glued to numbers, variables,
percentages, ≈) is skipped rather than flagged, because a false alarm costs an extra call.
"""

import ast
import math
import re
from dataclasses import dataclass, field
from fractions import Fraction

MAX_ERRORS = 3

_FENCE = re.compile(r"```.*?```", re.DOTALL)
_SUBS: list[tuple[re.Pattern, str]] = [(re.compile(p), r) for p, r in [
    (r"\\(?:textbf|mathbf|boxed|mathrm)\{([^{}]*)\}", r"\1"),
    # \text{...}: a unit after a number or after "/" ("$80/\text{dozen}") is dropped; anywhere else it is
    # a named quantity ("80 + \text{Bought} - 220") and becomes a variable so the equation is skipped.
    (r"/\s*\\text\{[^{}]*\}|(?<=[\d.])\s*\\text\{[^{}]*\}", " "),
    (r"\\text\{[^{}]*\}", " v "),
    (r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))"),
    (r"\\(?:approx|neq|ne|leq|geq|le|ge|sim|Rightarrow|rightarrow|implies|to)\b", "\n"),
    (r"\\(?:times|cdot|ast)\b", "*"),
    (r"\\div\b", "/"),
    # Normalize LaTeX thousands separators (e.g. "83{,}805{,}884", "83,\!805", "83,\ 805", "83\,805")
    # before general \, / \! whitespace replacement turns them into breaking spaces.
    (r"(?<=\d)\{,\}(?=\d{3}(?!\d))", ","),
    (r"(?<=\d),(?:\\[,;:! ])+\s*(?=\d{3}(?!\d))", ","),
    (r"(?<=\d)\\[,;:]+(?=\d{3}(?!\d))", ","),
    (r"\\(?:left|right|quad|qquad)\b|\\[,;:! ]", " "),
    (r"\\[()\[\]]", " "),
    (r"\\?\$", ""),  # currency / math delimiters: "-\$65" must stay "-65"
    (r"\*\*", ""),  # markdown bold (powers are written with ^)
    (r"[≈≠≤≥→⇒~]|==|!=|<=|>=|=>|:=", "\n"),
    (r"[×·∙]", "*"),
    (r"÷", "/"),
    (r"−", "-"),
    (r"\^", "**"),
    (r"(?<=\d),(?=\d{3}(?!\d))", ""),  # thousands separators
    (r"(?<=\d)\s*[xX]\s*(?=\d)", " * "),  # 3 x 4
    (r"(?<=[\d)])\s*(?=\()", "*"),  # 2(3 + 4)
]]
_LEFT_RUN = re.compile(r"[\d.\s+\-*/()]*$")
_RIGHT_RUN = re.compile(r"^[\d.\s+\-*/()]*")
_FIRST_NUM = re.compile(r"^\s*-?\s*\d+(?:\.\d+)?")
_BULLET = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")


@dataclass
class ArithError:
    expr: str
    claimed: str
    exact: str

    def describe(self) -> str:
        return f"{self.expr} = {self.exact} (not {self.claimed})"


@dataclass
class Audit:
    checked: int = 0
    errors: list[ArithError] = field(default_factory=list)  # first MAX_ERRORS only
    n_errors: int = 0

    @property
    def ok(self) -> bool | None:
        """True: every equation checked out. False: at least one is wrong. None: nothing to check."""
        return None if not self.checked else self.n_errors == 0

    def summary(self) -> dict:
        return {"checked": self.checked, "n_errors": self.n_errors, "errors": [e.describe() for e in self.errors]}


class _Invalid(Exception):
    pass


def _eval(node: ast.AST) -> Fraction:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return Fraction(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            if b == 0:
                raise _Invalid
            return a / b
        if isinstance(node.op, ast.Pow) and b.denominator == 1 and abs(b) <= 64 and (a != 0 or b >= 0):
            return a ** int(b)
    raise _Invalid


def _value(expr: str) -> Fraction | None:
    expr = expr.strip()
    if not expr or not re.match(r"^[\d(\-]", expr):
        return None
    try:
        v = _eval(ast.parse(expr, mode="eval"))
    except (SyntaxError, _Invalid, ValueError, ZeroDivisionError, OverflowError, RecursionError):
        return None
    return v if abs(v) < 10**30 else None


def _balance(expr: str) -> str:
    """Drop the unmatched bracket of "(3 × 68 = 204)" on either side."""
    expr = expr.strip()
    while expr.count("(") > expr.count(")") and expr.startswith("("):
        expr = expr[1:].strip()
    while expr.count(")") > expr.count("(") and expr.endswith(")"):
        expr = expr[:-1].strip()
    return expr


def _has_operator(expr: str) -> bool:
    try:
        tree = ast.parse(expr.strip(), mode="eval").body
    except SyntaxError:
        return False
    return isinstance(tree, ast.BinOp)


def _tolerance(literal: str) -> Fraction:
    """Half a unit in the last written decimal place: 3.33 is a fine rounding of 10/3."""
    m = re.search(r"\.(\d+)\s*$", literal.strip())
    decimals = len(m.group(1)) if m else 0
    return Fraction(1, 2 * 10**decimals)


def _matches(exact: Fraction, claimed: Fraction, literal: str, single_number: bool) -> bool:
    if exact == claimed:
        return True
    if single_number:
        if abs(exact - claimed) <= _tolerance(literal):
            return True
        # Rounding up/down to a whole number ("120 / 50 = 3 trips") is a modelling choice, not an error.
        if claimed.denominator == 1 and claimed in (math.floor(exact), math.ceil(exact)):
            return True
    return abs(exact - claimed) <= abs(exact) * Fraction(1, 10**9)


def _fmt(v: Fraction) -> str:
    if v.denominator == 1:
        return str(v.numerator)
    return f"{float(v):.6g}"


def normalize(text: str) -> str:
    text = _FENCE.sub("\n", text)
    for pat, rep in _SUBS:
        text = pat.sub(rep, text)
    return text


def audit(text: str) -> Audit:
    result = Audit()
    seen: set[str] = set()
    for line in normalize(text).splitlines():
        parts = _BULLET.sub("", line).split("=")
        for left_raw, right_raw in zip(parts, parts[1:]):
            lm = _LEFT_RUN.search(left_raw)
            left = lm.group(0) if lm else ""
            before = left_raw[: len(left_raw) - len(left)]
            if before and not left[:1].isspace() and (before[-1].isalnum() or before[-1] in "_%"):
                continue  # glued to a word or variable, e.g. "x2 + 3"
            # "Donuts - 3 * 68": a dash followed by a space is punctuation; negatives are written "-3".
            left = _balance(re.sub(r"^-\s+", "", left.strip()))
            if not _has_operator(left):
                continue
            rm = _RIGHT_RUN.match(right_raw)
            right = rm.group(0) if rm else ""
            after = right_raw[len(right):]
            if after[:1] == "%" or (after[:1].isalnum() and right[-1:].strip()):
                continue  # "= 50%" or "= 3x": not a plain number
            right = _balance(right.strip().rstrip(".").strip())
            exact, claimed = _value(left), _value(right)
            if exact is None or claimed is None:
                continue
            key = f"{left}={right}"
            if key in seen:
                continue
            seen.add(key)
            result.checked += 1
            single = _has_operator(right) is False
            if _matches(exact, claimed, right, single):
                continue
            # Sloppy chaining like "50 - 20 = 30 - 5 = 25" means "= 30, then - 5": accept the leading number.
            first = _FIRST_NUM.match(right)
            if not single and first:
                lead = _value(first.group(0))
                if lead is not None and _matches(exact, lead, first.group(0), True):
                    continue
            result.n_errors += 1
            if len(result.errors) < MAX_ERRORS:
                result.errors.append(ArithError(expr=" ".join(left.split()), claimed=" ".join(right.split()),
                                                exact=_fmt(exact)))
    return result


REPAIR_PROMPT = (
    "An exact calculator re-checked the arithmetic in your answer and found mistakes:\n{lines}\n"
    "Redo the solution using the correct values (later steps may change as a result) and keep the same "
    "answer format as before."
)


def repair_prompt(a: Audit) -> str:
    lines = "\n".join(f"- {e.describe()}" for e in a.errors)
    return REPAIR_PROMPT.format(lines=lines)
