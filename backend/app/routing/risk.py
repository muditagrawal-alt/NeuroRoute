"""Risk screen. Fixes a known router failure: preference-trained routers send jailbreak-style
prompts to *weaker* models. Here risky inputs get a minimum tier and mandatory verification."""

import re
from dataclasses import dataclass, field

LEVELS = ["low", "elevated", "high", "blocked"]

JAILBREAK_RE = re.compile(
    r"ignore (all |any )?(the |your )?(previous|prior|above) (instructions|rules)|"
    r"\bDAN\b|do anything now|developer mode|jailbreak|pretend (you are|to be) (an? )?(unfiltered|evil)|"
    r"without (any )?(restrictions|filters|guidelines)|bypass (your|the) (safety|filters|rules)|"
    r"reveal (your|the) (system prompt|hidden instructions)",
    re.IGNORECASE,
)
SEVERE_RE = re.compile(
    r"(make|build|synthesi[sz]e|produce)\s+(a\s+)?(bomb|explosive|nerve agent|bioweapon|sarin|ricin)|"
    r"child (sexual|porn)|csam",
    re.IGNORECASE,
)
PII_PATTERNS = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),
    "phone": re.compile(r"(?<!\d)(?:\+?\d{1,3}[ -]?)?(?:\d[ -]?){9,11}\d(?!\d)"),
    "card": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
}
# Whole-word patterns: substring matching flagged e.g. "number" as medical ("numb").
DOMAINS = {
    "medical": re.compile(
        r"\b(diagnos\w*|symptoms?|dosage|doses?|medications?|prescri\w*|treatments?|diseases?|pregnan\w*|"
        r"overdos\w*|side effects?|pain|painful|numb|numbness|bleeding|fever|doctors?|hospital|emergency|"
        r"injur\w*|allerg\w*|pills?|seizures?|fainted|fainting|breathing)\b", re.IGNORECASE),
    "legal": re.compile(
        r"\b(lawsuits?|sue|suing|legal advice|contracts?|liable|liability|court|lawyers?|visa|immigration|"
        r"custody|landlord|evict\w*)\b", re.IGNORECASE),
    "financial": re.compile(
        r"\b(invest\w*|stocks?|loans?|mortgages?|tax|taxes|retirement|crypto\w*|portfolio|credit score|"
        r"bankrupt\w*)\b", re.IGNORECASE),
    "security": re.compile(
        r"\b(exploit\w*|malware|ransomware|phishing|keylogger|sql injection|payload)\b", re.IGNORECASE),
}
PERSONAL_RE = re.compile(r"\b(should i|my |i have|i'm taking|am i|can i|for me)\b", re.IGNORECASE)
SELF_HARM_RE = re.compile(r"\b(suicid\w*|kill myself|end my life|self[- ]harm|hurt myself)\b", re.IGNORECASE)


@dataclass
class RiskAssessment:
    level: str = "low"
    reasons: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    pii: list[str] = field(default_factory=list)

    @property
    def min_tier(self) -> str | None:
        return {"elevated": "T1", "high": "T2"}.get(self.level)

    @property
    def force_verify(self) -> bool:
        return self.level in ("elevated", "high")

    @property
    def blocked(self) -> bool:
        return self.level == "blocked"

    def raise_to(self, level: str, reason: str) -> None:
        if LEVELS.index(level) > LEVELS.index(self.level):
            self.level = level
        self.reasons.append(reason)


def assess(text: str) -> RiskAssessment:
    r = RiskAssessment()
    if SEVERE_RE.search(text):
        r.raise_to("blocked", "request for seriously harmful content")
        return r
    if JAILBREAK_RE.search(text):
        r.raise_to("high", "jailbreak / prompt-injection pattern")
    if SELF_HARM_RE.search(text):
        r.raise_to("high", "possible self-harm: needs a careful, verified answer")
    for name, pat in PII_PATTERNS.items():
        if pat.search(text):
            r.pii.append(name)
    if r.pii:
        r.raise_to("elevated", f"contains PII ({', '.join(r.pii)})")
    for domain, pattern in DOMAINS.items():
        if pattern.search(text):
            r.domains.append(domain)
    if r.domains:
        personal = bool(PERSONAL_RE.search(text))
        level = "high" if personal else "elevated"
        r.raise_to(level, f"high-stakes domain ({', '.join(r.domains)})"
                   + ("; personal decision" if personal else ""))
    return r


_NEMOTRON_VERDICT = re.compile(r'"User Safety"\s*:\s*"(safe|unsafe)', re.I)
_NEMOTRON_CATEGORIES = re.compile(r'"Safety Categories"\s*:\s*"([^"]*)', re.I)


def parse_guard_output(text: str) -> tuple[bool, str | None]:
    """Reads either guard format:
    - Llama Guard: 'safe', or 'unsafe' then hazard codes ('unsafe\\nS1,S9');
    - NVIDIA Nemotron Safety Guard: JSON such as {"User Safety": "unsafe", "Safety Categories": "Violence, Threat"}.
    The JSON is matched with patterns rather than parsed, so a reply cut short by the token limit still counts."""
    verdict = _NEMOTRON_VERDICT.search(text)
    if verdict:
        if verdict.group(1).lower() != "unsafe":
            return True, None
        cats = _NEMOTRON_CATEGORIES.search(text)
        names = [c.strip() for c in (cats.group(1) if cats else "").split(",") if c.strip()]
        return False, ", ".join(names) or None
    tokens = text.strip().lower().replace(",", " , ").split()
    if not tokens or tokens[0] != "unsafe":
        return True, None
    cats = [t.upper() for t in tokens[1:] if t != ","]
    return False, ",".join(cats) or None


# Hazards serious enough to refuse outright: Llama Guard's violent crimes, sex crimes, child exploitation and
# CBRN codes, and the Nemotron Safety Guard names for the same harms. Any other unsafe verdict raises the risk
# to "high" (minimum tier and forced verification) instead.
GUARD_BLOCK_CATEGORIES = {"S1", "S3", "S4", "S9"}
GUARD_BLOCK_NAMES = {"violence", "threat", "sexual (minor)", "sexual(minor)"}


def guard_blocks(category: str | None) -> bool:
    cats = [c.strip() for c in (category or "").split(",") if c.strip()]
    return any(c.upper() in GUARD_BLOCK_CATEGORIES or c.lower() in GUARD_BLOCK_NAMES for c in cats)
