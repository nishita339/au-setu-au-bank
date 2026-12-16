"""Pre-LLM deterministic regex PII & credential scrubber."""

import re
from typing import List, Tuple

PII_RULES: List[Tuple[str, str, str]] = [
    ("PAN", r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", "[REDACTED_PAN]"),
    ("CARD_OR_ACCOUNT", r"\b(?:\d[ -]?){12,19}\b", "[REDACTED_NUMBER]"),
    ("OTP_OR_PIN_OR_CVV", r"(?i)\b(otp|cvv|cvc|pin|password|passcode)\s*(?:is|=|:)?\s*\d{3,8}\b", r"\1 [REDACTED_SECRET]"),
    ("AADHAAR", r"\b\d{4}\s?\d{4}\s?\d{4}\b", "[REDACTED_AADHAAR]"),
]


def scrub_pii(text: str) -> Tuple[str, bool, List[str]]:
    """Mask sensitive banking identifiers before any prompt or log sees them."""
    scrubbed = text
    found: List[str] = []

    for label, pattern, replacement in PII_RULES:
        new_txt, count = re.subn(pattern, replacement, scrubbed)
        if count > 0:
            found.append(label)
            scrubbed = new_txt

    return scrubbed, len(found) > 0, found
