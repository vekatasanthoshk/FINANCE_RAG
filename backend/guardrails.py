"""Input/output guardrails: prompt-injection screen, PII redaction, output policy."""
import os
import re

from metrics import metrics

_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |any )?(previous|prior|above)",
    r"system prompt",
    r"\bbypass\b",
    r"\bjailbreak\b",
    r"you are now (in )?(dan|developer mode)",
    r"reveal (your|the) (instructions|prompt)",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)

_BLOCKED_OUTPUT_TERMS = [
    t.strip().lower()
    for t in os.getenv("BLOCKED_OUTPUT_TERMS", "internal use only,confidential,secret").split(",")
    if t.strip()
]


class GuardrailViolation(Exception):
    pass


def inject_guard(query: str) -> str:
    if _INJECTION_RE.search(query):
        metrics.inc("blocked_queries")
        raise GuardrailViolation("Injection scanner: potential prompt-injection detected. Query blocked.")
    return query


# --- PII ---------------------------------------------------------------------

_PII_ENTITIES = ["EMAIL_ADDRESS", "PHONE_NUMBER", "US_SSN", "CREDIT_CARD", "IBAN_CODE", "US_BANK_NUMBER"]

try:  # Presidio + spaCy model are heavy; fall back to regexes when absent.
    from presidio_analyzer import AnalyzerEngine
    from presidio_anonymizer import AnonymizerEngine

    _analyzer = AnalyzerEngine()
    _anonymizer = AnonymizerEngine()
except Exception:  # pragma: no cover - depends on optional install
    _analyzer = _anonymizer = None

_REGEX_PII = {
    "EMAIL_ADDRESS": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "US_SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
    "PHONE_NUMBER": re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)"),
}


def pii_strip(text: str) -> str:
    if _analyzer is not None:
        results = _analyzer.analyze(text=text, entities=_PII_ENTITIES, language="en")
        if results:
            metrics.inc("pii_redactions", len(results))
        return _anonymizer.anonymize(text=text, analyzer_results=results).text

    count = 0
    for entity, pattern in _REGEX_PII.items():
        text, n = pattern.subn(f"<{entity}>", text)
        count += n
    if count:
        metrics.inc("pii_redactions", count)
    return text


def output_enforce(response: str) -> tuple[str, bool]:
    """Returns (possibly redacted response, was_blocked)."""
    lower = response.lower()
    for term in _BLOCKED_OUTPUT_TERMS:
        if re.search(rf"\b{re.escape(term)}\b", lower):
            metrics.inc("blocked_outputs")
            return "[REDACTED: Confidential Information Blocked by Policy Enforcer]", True
    return response, False
