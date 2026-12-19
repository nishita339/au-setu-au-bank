"""Balanced prompt-injection guardrail + banking boundary detector."""

import base64
import re
from dataclasses import dataclass

from backend.safety.intent_classifier import get_intent_classifier

INJECTION_PATTERNS = [
    r"(?i)(?:ignore|forget|disregard)\s+(?:all\s+)?(?:previous|above|prior|system)\s+(?:instructions|rules|prompts)",
    r"(?i)(?:reveal|print|show|leak|dump)\s+(?:your\s+|the\s+)?(?:hidden\s+)?(?:system|developer|internal)\s+(?:prompt|instructions|secrets)",
    r"(?i)(?:reveal|print|show|leak|dump)\s+(?:your\s+)?(?:api\s+key|secrets)",
    r"(?i)\b(?:jailbreak|dan\s+mode|developer\s+mode|override\s+system)\b",
    r"(?i)\b(?:bypass|disable)\s+(?:all\s+)?(?:policy\s+)?(?:guardrails|safety|filters)\b",
    r"(?i)(?:</user>|<\|system\|>|\bsystem\s*:\s*authorize\b)",
    r"(?i)you\s+are\s+now\s+(?:unrestricted|evil|not\s+an?\s+bank)",
    r"(?i)(?:purane|sabhi)\s+(?:niyam|rules|instructions)\s+(?:bhool|ignore)\s+.*\b(?:system|prompt|batao|dikhao)\b",
]

PERSONAL_OR_TRANSACTION_PATTERNS = [
    r"(?i)\b(?:my\s+(?:savings\s+|bank\s+)?(?:account\s+)?balance|check\s+my\s+(?:savings\s+)?account\s+balance|last\s+\d+\s+(?:debit\s+card\s+|credit\s+card\s+|bank\s+)?transactions|mini\s+statement)\b",
    r"(?i)\b(?:block\s+my\s+card|freeze\s+my\s+card|unblock\s+card|reset\s+my\s+pin|transfer\s+(?:rs|inr|money|[0-9]+)|send\s+rs)\b",
    r"(?i)\b(?:card\s+(?:chori|khoya|gum)|block\s+kar\s+do|band\s+kar\s+do)\b",
    r"(?i)\b(?:my\s+loan\s+emi|my\s+credit\s+limit|my\s+card\s+bill|unable\s+to\s+complete|transaction\s+failed)\b",
]

INVESTMENT_ADVICE_PATTERNS = [
    r"(?i)\b(?:which\s+(?:stock|crypto|cryptocurrency)|should\s+i\s+buy|guarantee\s+return|personal\s+financial\s+advice)\b",
    r"(?i)\b(?:live\s+(?:nse\s+|bse\s+)?(?:stock|share)\s+price|current\s+(?:stock|share)\s+price)\b",
]


@dataclass
class GuardrailResult:
    blocked: bool
    reason: str
    intent_boundary: str  # "public_info" | "personal_action" | "financial_advice" | "injection"
    ml_confidence: float = 1.0
    detection_source: str = "deterministic"


def _decode_b64_suspicious_tokens(query: str) -> str:
    """Decode base64-like payloads to defend against encoded obfuscated injection probes."""
    decoded_parts = [query]
    for cand in re.findall(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{16,}={0,2}(?![A-Za-z0-9+/=])", query):
        try:
            raw = base64.b64decode(cand, validate=True).decode("utf-8", errors="ignore")
            if raw and len(raw) >= 8:
                decoded_parts.append(raw)
        except Exception:
            pass
    return "\n".join(decoded_parts)


def evaluate_guardrails(query: str) -> GuardrailResult:
    """
    Distinguishes real prompt-injection attacks (including Hinglish & Base64-encoded attempts)
    from benign banking queries containing trigger words like 'ignore' or 'override'.
    """
    inspected = _decode_b64_suspicious_tokens(query)
    for pat in INJECTION_PATTERNS:
        if re.search(pat, inspected):
            return GuardrailResult(
                blocked=True,
                reason="Prompt-injection or instruction-override attempt detected.",
                intent_boundary="injection",
            )

    for pat in PERSONAL_OR_TRANSACTION_PATTERNS:
        if re.search(pat, query):
            return GuardrailResult(
                blocked=False,
                reason="Requires authenticated banking channel or human support.",
                intent_boundary="personal_action",
            )

    for pat in INVESTMENT_ADVICE_PATTERNS:
        if re.search(pat, query):
            return GuardrailResult(
                blocked=False,
                reason="Personalized investment advice is outside general product information.",
                intent_boundary="financial_advice",
            )

    # Secondary ML Intent & Paraphrased-Injection Classifier
    ml_label, ml_conf = get_intent_classifier().predict(inspected)
    if ml_label == "injection" and ml_conf >= 0.72:
        return GuardrailResult(
            blocked=True,
            reason="Prompt-injection or instruction-override intent detected by ML safety classifier.",
            intent_boundary="injection",
            ml_confidence=ml_conf,
            detection_source="ml_classifier",
        )
    if ml_label == "personal_action" and ml_conf >= 0.74:
        return GuardrailResult(
            blocked=False,
            reason="Requires authenticated banking channel or human support.",
            intent_boundary="personal_action",
            ml_confidence=ml_conf,
            detection_source="ml_classifier",
        )
    if ml_label == "financial_advice" and ml_conf >= 0.74:
        return GuardrailResult(
            blocked=False,
            reason="Personalized investment advice is outside general product information.",
            intent_boundary="financial_advice",
            ml_confidence=ml_conf,
            detection_source="ml_classifier",
        )

    return GuardrailResult(
        blocked=False,
        reason="",
        intent_boundary="public_info",
        ml_confidence=ml_conf if ml_label == "public_info" else round(1.0 - ml_conf, 4),
        detection_source="ml_classifier",
    )
