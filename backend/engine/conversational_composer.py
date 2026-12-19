"""Multilingual, entity-focused conversational response formatter for AU-Setu."""

import re
from typing import Any, Dict, List, Tuple

ENTITY_GROUPS: List[Tuple[str, Tuple[str, ...]]] = [
    ("zenith+", ("zenith+", "zenith plus", "au zenith")),
    ("lit", ("au lit", "lit card", " lit ")),
    ("vetta", ("vetta",)),
    ("altura", ("altura",)),
    ("traverse", ("traverse",)),
    ("bsbda", ("bsbda", "basic savings")),
    ("digital savings", ("digital savings",)),
    ("royale", ("royale",)),
    ("platinum", ("platinum",)),
    ("value", ("value savings",)),
    ("debit card", ("debit card", "atm card")),
    ("current account", ("current account", "vyapar")),
    ("home loan", ("home loan", "housing loan")),
    ("personal loan", ("personal loan",)),
    ("car loan", ("car loan", "vehicle loan", "auto loan")),
    ("gold loan", ("gold loan",)),
    ("recurring deposit", ("recurring deposit", " rd ")),
    ("upi", ("upi",)),
    ("neft", ("neft", "rtgs", "imps")),
    ("locker", ("locker", "safe deposit")),
    ("fastag", ("fastag",)),
    ("kyc", ("kyc", "re-kyc")),
    ("au 0101", ("au 0101", "netbanking", "mobile banking")),
    ("sanjay agarwal", ("what is au small finance bank", "about au", "au bank kya hai")),
]

HI_KEY_MAP: Dict[str, str] = {
    "Card Variant": "कार्ड प्रकार",
    "Joining & Annual Fee": "जॉइनिंग व वार्षिक शुल्क",
    "Annual Fee Waiver Condition": "वार्षिक शुल्क माफ़ी शर्त",
    "Cash Advance / Withdrawal Fee": "नकद निकासी शुल्क",
    "Revolving Interest Rate (Monthly)": "मासिक ब्याज दर",
    "Forex Markup": "फॉरेक्स मार्कअप",
    "Daily Balance Slab": "दैनिक बैलेंस स्लैब",
    "Interest Rate (p.a.)": "वार्षिक ब्याज दर (p.a.)",
    "Rate of Interest applicable (per annum)": "वार्षिक ब्याज दर (p.a.)",
    "Interest Rates (Per annum)": "वार्षिक ब्याज दर (p.a.)",
    "Interest Rates (per annum)": "वार्षिक ब्याज दर (p.a.)",
    "Annualized Yield": "वार्षिक यील्ड",
    "Payout Frequency": "ब्याज भुगतान",
    "Account Variant": "खाता प्रकार",
    "Minimum Balance (AMB)": "न्यूनतम बैलेंस (AMB)",
    "Key Debit Card & Best Fit": "डेबिट कार्ड व मुख्य लाभ",
    "Tenure": "अवधि",
    "Regular Interest Rate (p.a.)": "सामान्य ब्याज दर",
    "Annualized Yield": "वार्षिक यील्ड",
    "Senior Citizen Advantage": "वरिष्ठ नागरिक अतिरिक्त लाभ",
    "Service Need": "सेवा आवश्यकता",
    "Official Channel": "आधिकारिक माध्यम",
    "Contact / Availability": "संपर्क / समय",
    "Fee Item": "शुल्क मद",
}

FIELD_KEYWORDS: List[Tuple[str, Tuple[str, ...]]] = [
    ("Cash Advance / Withdrawal Fee", ("cash", "withdrawal", "advance", "nikalne", "atm", "नकद")),
    ("Annual Fee Waiver Condition", ("waive", "waiver", "maaf", "spend", "माफ")),
    ("Joining & Annual Fee", ("joining", "annual", "fee", "charge", "kitna", "शुल्क")),
    ("Revolving Interest Rate (Monthly)", ("revolving", "interest", "monthly", "byaj", "ब्याज")),
    ("Forex Markup", ("forex", "markup", "international", "foreign")),
    ("Interest Rate (p.a.)", ("interest", "rate", "slab", "byaj", "ब्याज", "दर")),
    ("Regular Interest Rate (p.a.)", ("fd", "fixed deposit", "interest", "rate", "senior", "byaj")),
    ("Minimum Balance (AMB)", ("minimum", "zero", "balance", "amb", "balnce", "ज़ीरो", "बैलेंस")),
]


def _extract_entities_from_query(query: str, norm_query: str) -> List[str]:
    blob = f" {query.lower()} {norm_query.lower()} "
    matched: List[str] = []
    for canonical, aliases in ENTITY_GROUPS:
        if any(a in blob for a in aliases):
            matched.append(canonical)
    return matched


def _preferred_fields(query: str, norm_query: str) -> List[str]:
    blob = f"{query.lower()} {norm_query.lower()}"
    fields: List[str] = []
    for col, kws in FIELD_KEYWORDS:
        if any(k in blob for k in kws):
            fields.append(col)
    return fields


def _parse_kv_pairs(line: str) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    # Split only at column boundaries (avoid breaking semicolons inside parenthetical text)
    for part in re.split(r";\s+(?=[A-Za-z][^:;]{1,44}:)", line):
        if ":" in part:
            k, v = part.split(":", 1)
            k_clean = k.strip()
            v_clean = v.strip()
            if k_clean and v_clean:
                pairs.append((k_clean, v_clean))
    return pairs


def _localize_value(val: str, language: str) -> str:
    if language != "hi":
        return val
    out = val
    replacements = [
        ("Nil (Zero / Waived)", "शून्य / Nil (कोई शुल्क नहीं)"),
        ("Monthly interest payout", "मासिक ब्याज भुगतान"),
        ("Zero balance (Rs. 0)", "ज़ीरो बैलेंस (Rs. 0)"),
        ("Zero / Paperless Video KYC onboarding", "ज़ीरो बैलेंस / पेपरलेस Video KYC"),
        ("whichever is higher", "(जो अधिक हो)"),
        ("2.5% of cash amount or Rs. 500", "2.5% नकद राशि या न्यूनतम Rs. 500"),
        ("Rate of Interest applicable (per annum)", "वार्षिक ब्याज दर"),
        ("Daily Balance", "दैनिक बैलेंस"),
        ("Up to +0.50% p.a. extra", "+0.50% p.a. अतिरिक्त लाभ"),
        ("Senior Citizens up to 7.90% p.a.", "वरिष्ठ नागरिकों के लिए 7.90% p.a. तक"),
        ("Valid PAN Card (mandatory original PAN during Video KYC call)", "मान्य PAN कार्ड (Video KYC के दौरान मूल PAN अनिवार्य)"),
        ("Aadhaar Number linked with an active mobile number for OTP-based e-KYC", "OTP-आधारित e-KYC के लिए मोबाइल नंबर से लिंक Aadhaar"),
        ("8:00 AM to 8:00 PM daily via AU 0101 App or au.bank.in", "सुबह 8:00 AM से रात 8:00 PM तक (AU 0101 App या au.bank.in पर)"),
    ]
    for en, hi in replacements:
        out = out.replace(en, hi)
    return out


REGIONAL_INTROS: Dict[str, str] = {
    "hinglish": "AU Bank ki official website ke mutabik:",
    "hi": "AU स्मॉल फाइनेंस बैंक की आधिकारिक वेबसाइट जानकारी के अनुसार:",
    "mr": "AU स्मॉल फायनान्स बँकेच्या अधिकृत वेबसाइटवरील माहितीनुसार:",
    "gu": "AU સ્મોલ ફાઇનાન્સ બેંકની સત્તાવાર વેબસાઇટ માહિતી મુજબ:",
    "ta": "AU ஸ்மால் ஃபைனான்ஸ் வங்கியின் அதிகாரப்பூர்வ இணையதள தகவலின்படி:",
    "bn": "AU স্মল ফাইন্যান্স ব্যাংকের অফিসিয়াল ওয়েবসাইটের তথ্য অনুযায়ী:",
    "en": "From AU Small Finance Bank's official website:",
}


def _format_kv_item(pairs: List[Tuple[str, str]], cid: int, language: str, focus_cols: List[str]) -> str:
    subject_k, subject_v = pairs[0]
    details = pairs[1:]
    if focus_cols:
        narrowed = [p for p in details if p[0] in focus_cols or ("Senior" in p[0] and "senior" in " ".join(focus_cols).lower())]
        # Keep joining/waiver alongside primary match if helpful, otherwise only matched columns
        if narrowed:
            details = narrowed[:3]

    rendered_parts: List[str] = []
    for k, v in details[:4]:
        k_disp = HI_KEY_MAP.get(k, k) if language in ("hi", "mr") else k
        v_disp = _localize_value(v, language)
        rendered_parts.append(f"**{k_disp}:** {v_disp}")

    joined = " • ".join(rendered_parts) if rendered_parts else _localize_value(subject_v, language)
    if language in ("hi", "mr", "gu", "ta", "bn", "hinglish"):
        return f"- **{subject_v}:** {joined} [{cid}]"
    return f"- **{subject_v}** — {joined} [{cid}]"


def suggest_follow_ups(query: str, language: str) -> List[str]:
    q_low = query.lower()
    if any(w in q_low for w in ("zenith", "lit", "vetta", "altura", "card")):
        if language == "hinglish":
            return [
                "Zenith+ par annual fee waiver kitne spend par hai?",
                "AU LIT aur Zenith+ ka forex markup compare karo",
                "Savings account interest rate kitna hai?",
            ]
        if language == "hi":
            return [
                "Zenith+ कार्ड की वार्षिक शुल्क माफ़ी शर्त क्या है?",
                "बचत खाता ब्याज दर (Savings Interest) बताएं",
                "Video Banking का समय क्या है?",
            ]
        return [
            "What is the annual fee waiver spend for Zenith+?",
            "Compare AU Zenith+ and LIT forex markup",
            "Show AU Savings Account interest slabs",
        ]

    if any(w in q_low for w in ("fd", "fixed deposit", "savings", "khata", "byaj", "बचत", "ब्याज")):
        if language == "hinglish":
            return [
                "Senior citizen FD interest rate kitna hai?",
                "Digital Savings Account kholne ke liye kya documents chahiye?",
                "Zenith+ aur LIT card fees compare karo",
            ]
        if language == "hi":
            return [
                "वरिष्ठ नागरिक (Senior Citizen) FD ब्याज दर क्या है?",
                "बचत खाता खोलने के लिए आवश्यक दस्तावेज क्या हैं?",
                "AU 0101 व ग्राहक सहायता नंबर बताएं",
            ]
        return [
            "Show Fixed Deposit rates for Senior Citizens",
            "Documents needed for Digital Savings Account",
            "Compare AU BSBDA vs Digital Savings Account",
        ]

    if language == "hinglish":
        return [
            "Zenith+ aur LIT card cash withdrawal fee batao",
            "Zero balance khata kaise khole?",
            "FD par highest interest rate kitna hai?",
        ]
    if language == "hi":
        return [
            "AU बैंक बचत खाता ब्याज दर क्या है?",
            "Zenith+ क्रेडिट कार्ड शुल्क बताएं",
            "Video Banking का समय क्या है?",
        ]
    return [
        "Compare AU Zenith+ and LIT cash advance fees",
        "What is the highest AU Fixed Deposit interest rate?",
        "Documents required to open AU Digital Savings Account",
    ]


def compose_conversational_answer(
    query: str,
    normalized_query: str,
    language: str,
    contexts: List[Dict[str, Any]],
    route_info: Dict[str, Any],
    url_to_cid: Dict[str, int],
) -> str:
    """
    Build a concise, clean, human-readable multilingual Markdown response strictly grounded
    in retrieved AU Bank chunks with inline [1][2] citations.
    """
    entities = _extract_entities_from_query(query, normalized_query)
    focus_cols = _preferred_fields(query, normalized_query)

    # Filter contexts if customer named specific products (word-boundary safe so 'lit' != 'utility')
    selected_contexts = list(contexts)
    if entities:
        ent_matches = [
            item
            for item in contexts
            if any(
                re.search(r"(?<![a-z0-9])" + re.escape(ent) + r"(?![a-z0-9])", item["chunk"]["text"].lower())
                for ent in entities
            )
        ]
        if ent_matches:
            selected_contexts = ent_matches

    # When querying FD/Savings rates or comparing items (not account opening KYC docs), prioritize structured table rows
    kv_contexts = [it for it in selected_contexts if ";" in it["chunk"]["text"] and ":" in it["chunk"]["text"]]
    q_norm_low = normalized_query.lower()
    if kv_contexts and any(w in q_norm_low for w in ("rate", "fee", "interest")) and "documents" not in q_norm_low:
        other_contexts = [it for it in selected_contexts if it not in kv_contexts]
        selected_contexts = kv_contexts + other_contexts

    bullets: List[str] = []
    footnotes: List[str] = []
    seen_texts = set()

    # Rank narrative lines across retrieved items by query overlap so direct facts lead first
    q_toks = set(re.findall(r"[a-z0-9\+]+", f"{query} {normalized_query}".lower()))
    scored_narratives: List[Tuple[int, int, str]] = []
    order_idx = 0

    for item in selected_contexts[:4]:
        ch = item["chunk"]
        cid = url_to_cid[ch["url"]]
        raw_lines = [
            ln.strip()
            for ln in ch["text"].splitlines()
            if ln.strip() and not ln.startswith("Document:")
        ]
        for ln in raw_lines:
            if ln.startswith("|"):
                continue
            if ln.startswith("Footnotes:"):
                fn = ln.replace("Footnotes:", "").strip()
                fn_clean = "\n".join(x for x in fn.splitlines() if not x.strip().startswith("|"))
                if fn_clean and fn_clean not in footnotes:
                    footnotes.append(fn_clean)
                continue

            if ";" in ln and ":" in ln:
                pairs = _parse_kv_pairs(ln)
                if len(pairs) >= 2:
                    formatted = _format_kv_item(pairs, cid, language, focus_cols)
                    if formatted not in seen_texts:
                        seen_texts.add(formatted)
                        bullets.append(formatted)
                    continue

            # Clean narrative/list line (strip only "Last updated: DD Month YYYY" header prefix)
            stripped = re.sub(
                r"^Last updated:\s*(?:\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})\s*",
                "",
                ln,
                flags=re.I,
            ).strip()
            sub_items = [s.strip(" -") for s in re.split(r"\s+-\s+", stripped) if s.strip(" -")]
            for clean_ln in sub_items:
                low_cln = clean_ln.lower()
                if clean_ln.rstrip().endswith("?"):
                    continue
                if len(clean_ln) < 12 or low_cln in ("apply now", "learn more", "invest in sips", "get video assistance", "we help you fulfill all your dreams"):
                    continue
                if len(clean_ln) < 24 and not re.search(r"(\d|%|rs\.?|inr|am|pm|au\s*0101|upi|kyc|pan)", low_cln):
                    continue
                overlap = len(q_toks & set(re.findall(r"[a-z0-9\+]+", low_cln)))
                scored_narratives.append((-overlap, order_idx, f"- {_localize_value(clean_ln, language)} [{cid}]"))
                order_idx += 1

    if len(bullets) < 5 and scored_narratives:
        scored_narratives.sort(key=lambda x: (x[0], x[1]))
        for _, _, line_bullet in scored_narratives:
            if line_bullet not in seen_texts:
                seen_texts.add(line_bullet)
                bullets.append(line_bullet)
            if len(bullets) >= 5:
                break

    if not bullets:
        fallback = selected_contexts[0]["chunk"]["text"].splitlines()[-1].strip()
        cid = url_to_cid[selected_contexts[0]["chunk"]["url"]]
        bullets = [f"- {_localize_value(fallback, language)} [{cid}]"]

    intro = REGIONAL_INTROS.get(language, REGIONAL_INTROS["en"])
    parts = [intro, ""] + bullets[:5]

    if footnotes:
        fn_txt = re.sub(r"^(?:Note:\s*)+", "", footnotes[0], flags=re.I)[:220].strip()
        if language == "hi":
            parts.append(f"\n> **महत्वपूर्ण नोट:** {_localize_value(fn_txt, language)}")
        elif language == "hinglish":
            parts.append(f"\n> **Note:** {fn_txt}")
        else:
            parts.append(f"\n> **Note:** {fn_txt}")

    if route_info.get("clarification_note"):
        parts.append(f"\n_Note: {route_info['clarification_note']}_")
    if route_info.get("conflict_note"):
        if language == "hinglish":
            parts.append("\n_Safeguard Notice: Purane (/old/) archive PDFs ko quarantine kiya gaya hai taaki sirf latest 2026 rates dikhaye jaayein._")
        elif language == "hi":
            parts.append("\n_सुरक्षा सूचना: पुराने (/old/) दस्तावेज़ों को अलग रखकर केवल नवीनतम 2026 विवरण दिखाया गया है।_")
        else:
            parts.append(f"\n_{route_info['conflict_note']}_")

    return "\n".join(parts)
