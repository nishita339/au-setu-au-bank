"""Hinglish spelling-noise repair, script detection, and multi-turn context resolution."""

import re
from typing import Dict, List, Tuple

TYPO_AND_HINGLISH_MAP: Dict[str, str] = {
    "savng": "savings",
    "savingss": "savings",
    "accnt": "account",
    "acnt": "account",
    "khata": "savings account",
    "kholne": "open",
    "kholna": "open",
    "byaj": "interest rate",
    "intrest": "interest",
    "chrg": "charge",
    "chrge": "charge",
    "chargs": "charges",
    "fees": "fee charges",
    "kitna": "rate fee amount",
    "kya": "what",
    "kaise": "how",
    "kaunsa": "which",
    "kaunsi": "which",
    "chahiye": "required",
    "balnce": "balance",
    "blnce": "balance",
    "zero": "zero",
    "nikalne": "cash advance withdrawal",
    "withdrawal": "cash advance withdrawal",
    "waive": "waiver",
    "maaf": "waiver",
    "dastavej": "documents",
    "kagaz": "documents",
    "docs": "documents",
    "band": "block",
    "khoya": "lost block",
    "chori": "stolen block",
    "shaakha": "branch",
    "shakha": "branch",
    "nazdeek": "nearest",
    "paas": "nearest",
    "byapar": "vyapar",
    "behtar": "best compare",
    "fayda": "benefits",
    "creditcard": "credit card",
    "atm": "atm cash",
    "paisa": "balance money",
    "rupaye": "rupees",
    "batao": "tell explain",
    "samjhao": "explain simple",
    "bina": "without",
    "mein": "in",
    "aur": "and",
    "pe": "on",
    "par": "on",
    "ke": "for",
    "liye": "for",
    "banao": "open",
    "lena": "apply",
    "fd": "fixed deposit",
    "fdr": "fixed deposit",
    "buzurg": "senior citizen",
    "varishth": "senior citizen",
    "ghar": "home loan",
    "homeloan": "home loan",
    "dukaan": "vyapar current account",
    "vyapari": "vyapar current account",
    "nri": "nri fcnr",
}

HINGLISH_MARKERS = {
    "kya", "kitna", "kaise", "kaunsa", "kaunsi", "chahiye", "khata", "byaj",
    "mein", "aur", "hai", "hota", "lagta", "nikalne", "batao", "samjhao",
    "kholna", "kholne", "pe", "ispe", "uska", "bhi", "nahi", "maaf", "band",
}

ENTITY_KEYWORDS = (
    "zenith+", "zenith", "lit", "vetta", "altura", "traverse",
    "digital savings", "royale", "platinum", "value", "bsbda",
    "vyapar", "video kyc", "au 0101", "credit card", "savings account",
)


def detect_language_script(text: str) -> str:
    """Detect whether query is Devanagari Hindi ('hi'), Romanized Hinglish ('hinglish'), or English ('en')."""
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if len(tokens & HINGLISH_MARKERS) >= 1:
        return "hinglish"
    return "en"


def normalize_query_for_retrieval(
    query: str,
    history: List[Dict[str, str]] | None = None,
) -> Tuple[str, str, bool]:
    """
    Returns (normalized_search_query, detected_language, used_history_context).
    Repairs common Hinglish typos and carries over entity context on follow-up turns.
    """
    lang = detect_language_script(query)
    raw_tokens = re.findall(r"[A-Za-z0-9\+\u0900-\u097F]+", query.lower())

    repaired: List[str] = []
    for tok in raw_tokens:
        repaired.append(TYPO_AND_HINGLISH_MAP.get(tok, tok))

    # Map Devanagari banking terms into English retrieval anchors for cross-lingual parity
    devanagari_map = {
        "खाता": "savings account",
        "ब्याज": "interest rate",
        "दर": "rate",
        "शुल्क": "fee charges",
        "दस्तावेज": "documents kyc",
        "कागज": "documents kyc",
        "क्रेडिट": "credit card",
        "कार्ड": "card",
        "बचत": "savings",
        "शाखा": "branch",
        "खोलने": "open",
        "नकद": "cash advance withdrawal",
        "वार्षिक": "annual",
        "माफ": "waiver",
        "ज़ीरो": "zero balance",
        "जीरो": "zero balance",
        "बैलेंस": "balance",
        "पैन": "pan",
        "आधार": "aadhaar",
        "वीडियो": "video banking",
        "हेल्पलाइन": "helpline support",
        "सहायता": "support",
        "बंद": "block",
    }
    for hi_word, en_word in devanagari_map.items():
        if hi_word in query:
            repaired.append(en_word)

    normalized = " ".join(repaired)
    used_context = False

    # Carry forward prior product entity if follow-up uses anaphora ("ispe", "it", "that", "this")
    if history:
        has_anaphora = bool(
            re.search(r"\b(it|its|this|that|their|ispe|iske|iska|uspe|uske|same|card|account)\b", query.lower())
        )
        has_explicit_entity = any(ent in query.lower() for ent in ENTITY_KEYWORDS)
        if has_anaphora and not has_explicit_entity:
            for msg in reversed(history[-4:]):
                content_low = msg.get("content", "").lower()
                matched_entities = [ent for ent in ENTITY_KEYWORDS if ent in content_low]
                if matched_entities:
                    normalized = f"{matched_entities[0]} {normalized}"
                    used_context = True
                    break

    return normalized.strip(), lang, used_context
