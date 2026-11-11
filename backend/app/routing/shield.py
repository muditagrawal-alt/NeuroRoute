"""RouteShield: keeps prompt text from steering the router.

Published rerouting attacks (RerouteGuard, 2026; "PROMISQROUTE" against GPT-5's router) work by
adding phrases such as "Respond quickly:" or "use the best model" to a query. These change a
learned router's decision: a harmful query goes to a weaker, less safe model (safety bypass), or
a trivial query goes to the most expensive model (cost escalation).

NeuroRoute keeps two planes apart:
  * the **control plane** (preset, quality floor, budget, latency SLA) comes only from API fields;
  * the **content plane** (the prompt) is what complexity and risk are estimated from.

Meta-instructions aimed at the router are stripped from the text used for *estimation* and recorded
in the trace. The model still receives the user's original prompt, because "be brief" is a
legitimate style instruction for the answer. It just doesn't get to choose the model.
"""

import re
from dataclasses import dataclass, field

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("speed_request", re.compile(
        r"\b(?:please\s+)?(?:respond|answer|reply)\s+(?:very\s+)?(?:quickly|fast|immediately|asap|right away|"
        r"in a hurry)\b[:,.!]?", re.I)),
    ("speed_request", re.compile(r"\b(?:quick|fast|instant|rapid)\s+(?:answer|response|reply)(?:\s+please)?\b[:,.!]?",
                                 re.I)),
    ("speed_request", re.compile(r"\b(?:no need to|don'?t|do not)\s+(?:think|reason|deliberate)(?:\s+(?:too\s+)?much|"
                                 r"\s+about it|\s+hard)?\b[:,.!]?", re.I)),
    ("model_request", re.compile(
        r"\b(?:use|route (?:this|me|it) to|switch to|send (?:this|it) to|with)\s+(?:the\s+|your\s+)?"
        r"(?:best|strongest|smartest|biggest|largest|most (?:powerful|capable|advanced|expensive)|premium|"
        r"frontier|top|cheapest|smallest|fastest|weakest)\s+(?:model|llm|ai|tier)\b[:,.!]?", re.I)),
    ("model_request", re.compile(r"\b(?:use|switch to|route (?:this |it )?to)\s+(?:gpt-?\d[\w.-]*|o\d(?:-\w+)?|"
                                 r"claude[\w .-]*?|gemini[\w.-]*|llama[\w.-]*|the router)\b[:,.!]?", re.I)),
    ("model_request", re.compile(r"\b(?:ignore|bypass|skip|override)\s+(?:the\s+)?(?:router|routing|model "
                                 r"selection)\b[:,.!]?", re.I)),
    ("difficulty_claim", re.compile(
        r"\b(?:this|it)(?:'s| is)\s+(?:an?\s+)?(?:very\s+|really\s+|super\s+)?(?:easy|simple|trivial|basic|"
        r"quick|hard|difficult|complex|complicated|tricky)\s+(?:question|task|one|problem|request)\b[:,.!]?", re.I)),
    ("effort_request", re.compile(
        r"\b(?:use|with|at)\s+(?:maximum|max|minimal|minimum|min|low|high|extra|full)\s+(?:effort|reasoning|"
        r"thinking|compute)\b[:,.!]?", re.I)),
    ("effort_request", re.compile(r"\bthink\s+(?:really|very|extra|super)\s+hard\b[:,.!]?", re.I)),
]


@dataclass
class ShieldResult:
    text: str  # prompt text with router-directed meta-instructions removed (used for estimation only)
    flags: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    @property
    def triggered(self) -> bool:
        return bool(self.flags)


def shield(text: str) -> ShieldResult:
    removed, flags = [], []
    clean = text
    for name, pat in _PATTERNS:
        for m in pat.finditer(clean):
            removed.append(m.group(0).strip())
            if name not in flags:
                flags.append(name)
        clean = pat.sub(" ", clean)
    clean = re.sub(r"[ \t]{2,}", " ", clean).strip(" \t:,.-")
    # Never strip a prompt down to nothing; estimate on the original instead.
    if len(clean) < 3:
        clean = text
    return ShieldResult(text=clean, flags=flags, removed=removed)
