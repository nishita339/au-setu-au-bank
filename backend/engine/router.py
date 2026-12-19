"""3-Way Uncertainty, Conflict & Official Channel Router."""

from typing import Any, Dict, List

OFFICIAL_ESCALATIONS: List[Dict[str, str]] = [
    {"label": "AU 0101 App & NetBanking", "detail": "24/7 account balances, card blocking, limits & transfers"},
    {"label": "24/7 Toll-Free Banking", "detail": "1800 1200 1200 | 1800 26 66677"},
    {"label": "Credit Card Helpline", "detail": "1800 1200 1500 | creditcard.support@aubank.in"},
    {"label": "AU Video Banking", "detail": "8:00 AM – 8:00 PM daily via AU 0101 or au.bank.in"},
]


def decide_route(
    intent_boundary: str,
    retrieval_results: List[Dict[str, Any]],
    quarantined_matches: List[Dict[str, Any]],
    query: str,
) -> Dict[str, Any]:
    """
    Separates missing evidence, conflicting /old/ archive matches, personal/advice boundaries,
    and well-supported public banking queries.
    """
    if intent_boundary in ("personal_action", "financial_advice"):
        return {
            "route": "abstain_escalate",
            "reason": (
                "This request requires authenticated account access or personalized financial advice, "
                "which this public informational assistant cannot perform."
            ),
            "escalations": OFFICIAL_ESCALATIONS,
        }

    if not retrieval_results:
        if quarantined_matches:
            return {
                "route": "clarify_or_conflict",
                "reason": "Only archived /old/ schedule documents matched; no active 2026 document confirmed this fee.",
                "quarantined_matches": quarantined_matches,
                "escalations": OFFICIAL_ESCALATIONS[:2],
            }
        return {
            "route": "abstain_escalate",
            "reason": "No reliable information was found in approved AU Bank website pages.",
            "escalations": OFFICIAL_ESCALATIONS[:3],
        }

    top = retrieval_results[0]
    raw_signal = max(top["bm25_raw"], top["semantic_raw"] * 5.0)

    # Low retrieval relevance => abstain rather than hallucinate
    if top["bm25_raw"] < 0.35 and top["semantic_raw"] < 0.12:
        return {
            "route": "abstain_escalate",
            "reason": "Query appears outside approved AU Bank public website content.",
            "escalations": OFFICIAL_ESCALATIONS[:3],
        }

    # Generic ambiguous savings/card question without specific variant => answer + clarify
    q_low = query.lower()
    if any(w in q_low for w in ("suitable for me", "kaunsa best", "which savings account")) and len(retrieval_results) > 1:
        return {
            "route": "grounded_answer",
            "clarification_note": "Actual eligibility and minimum balance depend on your profile and city tier.",
            "quarantined_matches": quarantined_matches,
        }

    if quarantined_matches:
        stop = {"charges", "charge", "schedule", "account", "current", "bank", "fees", "fee", "archive", "what", "when", "minimum"}
        q_tokens = {w for w in query.lower().split() if len(w) > 3 and w not in stop}
        q_title_hits = max(
            len(q_tokens & set(m["title"].lower().split()))
            for m in quarantined_matches
        )
        top_title_hits = len(q_tokens & set(top["chunk"]["title"].lower().split()))
        if q_title_hits > 0 and q_title_hits > top_title_hits:
            return {
                "route": "clarify_or_conflict",
                "reason": (
                    "Only an archived (/old/) document matched this specific product name, so no active 2026 fee is quoted."
                ),
                "quarantined_matches": quarantined_matches,
                "escalations": OFFICIAL_ESCALATIONS[:2],
            }
        return {
            "route": "grounded_answer",
            "conflict_note": "Note: An older archived (/old/) PDF was quarantined so only active 2026 terms are cited.",
            "quarantined_matches": quarantined_matches,
        }

    return {"route": "grounded_answer", "raw_signal": raw_signal}
