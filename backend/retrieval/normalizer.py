"""Hinglish spelling-noise repair, script detection, and multi-turn context resolution."""

import re
from typing import Dict, List, Tuple

TYPO_AND_HINGLISH_MAP: Dict[str, str] = {
    "savng": "savings",
    "savingss": "savings",
    "accnt": "account",
    "acnt": "account",
    "khata": "savings account",
    "kholne": "open documents kyc",
    "kholna": "open documents kyc",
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
    "chahiye": "required documents",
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
    "gadi": "car vehicle loan",
    "gaadi": "car vehicle loan",
    "sona": "gold loan",
    "karza": "loan",
    "udhar": "loan",
    "rd": "recurring deposit",
    "dukaan": "current account",
    "vyapari": "current account",
    "nri": "nri fcnr",
    "locker": "bank locker safe deposit",
    "kyc": "kyc video verification update pan aadhaar",
    "netbanking": "netbanking au 0101 internet banking",
    "passbook": "savings account statement",
    "cheque": "cheque book current savings",
    "upi": "upi payment limit",
    "neft": "neft fund transfer charges",
    "rtgs": "rtgs fund transfer charges",
    "imps": "imps fund transfer charges",
    "debit": "debit card",
    "fastag": "fastag toll",
    "timing": "hours timing am pm",
    "timings": "hours timing am pm",
    "समय": "hours timing am pm",
}

HINGLISH_MARKERS = {
    "kya", "kitna", "kaise", "kaunsa", "kaunsi", "chahiye", "khata", "byaj",
    "mein", "aur", "hai", "hota", "lagta", "nikalne", "batao", "samjhao",
    "kholna", "kholne", "pe", "ispe", "uska", "bhi", "nahi", "maaf", "band",
    "karza", "kare", "karna", "milega", "milti", "namaste", "namaskar",
}

ENTITY_KEYWORDS = (
    "zenith+", "zenith", "lit", "vetta", "altura", "traverse",
    "digital savings", "royale", "platinum", "value", "bsbda",
    "regular current", "current account", "home loan", "personal loan",
    "car loan", "gold loan", "recurring deposit", "fixed deposit", "debit card",
    "vyapar", "video kyc", "au 0101", "credit card", "savings account",
    "upi", "neft", "rtgs", "imps", "locker", "fastag",
)


MARATHI_MARKERS = ("आहे", "काय", "कसे", "किती", "खाते", "व्याज", "कागदपत्रे", "माहिती")

INDIC_ANCHOR_MAP: Dict[str, str] = {
    # Hindi & Marathi Devanagari
    "खाता": "savings account",
    "खाते": "savings account",
    "ब्याज": "interest rate",
    "व्याज": "interest rate",
    "दर": "rate",
    "शुल्क": "fee charges",
    "फी": "fee charges",
    "दस्तावेज": "documents kyc",
    "कागदपत्रे": "documents kyc",
    "कागज": "documents kyc",
    "क्रेडिट": "credit card",
    "कार्ड": "card",
    "बचत": "savings",
    "शाखा": "branch",
    "खोलने": "open",
    "उघडण्यासाठी": "open",
    "नकद": "cash advance withdrawal",
    "रोख": "cash advance withdrawal",
    "वार्षिक": "annual",
    "माफ": "waiver",
    "ज़ीरो": "zero balance",
    "जीरो": "zero balance",
    "शून्य": "zero balance",
    "बैलेंस": "balance",
    "पैन": "pan",
    "आधार": "aadhaar",
    "वीडियो": "video banking",
    "हेल्पलाइन": "helpline support",
    "सहायता": "support",
    "मदत": "support",
    "बंद": "block",
    "एफडी": "fixed deposit",
    "वरिष्ठ": "senior citizen",
    # Gujarati
    "બચત": "savings",
    "ખાતું": "savings account",
    "ખાતા": "savings account",
    "વ્યાજ": "interest rate",
    "દર": "rate",
    "ફી": "fee charges",
    "ચાર્જ": "fee charges",
    "ક્રેડિટ": "credit card",
    "કાર્ડ": "card",
    "દસ્તાવેજ": "documents kyc",
    "શાખા": "branch",
    "બેલેન્સ": "balance",
    "ઝીરો": "zero balance",
    "સિનિયર": "senior citizen",
    "ફિક્સ્ડ": "fixed deposit",
    "ડિપોઝિટ": "fixed deposit",
    "રોકડ": "cash advance withdrawal",
    # Tamil
    "சேமிப்பு": "savings",
    "கணக்கு": "savings account",
    "வட்டி": "interest rate",
    "விகிதம்": "rate",
    "கட்டணம்": "fee charges",
    "கிரெடிட்": "credit card",
    "அட்டை": "card",
    "ஆவணங்கள்": "documents kyc",
    "கிளை": "branch",
    "வைப்பு": "fixed deposit",
    "பணம்": "cash advance",
    # Bengali
    "সেভিংস": "savings",
    "সঞ্চয়": "savings",
    "অ্যাকাউন্ট": "savings account",
    "খাতা": "savings account",
    "সুদ": "interest rate",
    "হার": "rate",
    "চার্জ": "fee charges",
    "ফি": "fee charges",
    "ক্রেডিট": "credit card",
    "কার্ড": "card",
    "নথি": "documents kyc",
    "কাগজপত্র": "documents kyc",
    "শাখা": "branch",
    "ফিক্সড": "fixed deposit",
}


def detect_language_script(text: str) -> str:
    """Detect Indic scripts ('hi', 'mr', 'gu', 'ta', 'bn', 'te', 'kn'), Romanized 'hinglish', or 'en'."""
    if re.search(r"[\u0A80-\u0AFF]", text):
        return "gu"
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn"
    if re.search(r"[\u0900-\u097F]", text):
        if any(m in text for m in MARATHI_MARKERS):
            return "mr"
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
    Repairs common Hinglish typos, maps multi-script Indic banking anchors, and carries context.
    """
    lang = detect_language_script(query)
    raw_tokens = re.findall(r"[A-Za-z0-9\+\u0900-\u0DFF]+", query.lower())

    repaired: List[str] = []
    for tok in raw_tokens:
        repaired.append(TYPO_AND_HINGLISH_MAP.get(tok, tok))

    for indic_word, en_word in INDIC_ANCHOR_MAP.items():
        if indic_word in query:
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
