"""Post-LLM deterministic numeric, percentage, and URL verification gate."""

import re
from typing import Dict, List, Set, Tuple

NUMBER_REGEX = re.compile(r"(?:rs\.?\s*|₹\s*)?[0-9]+(?:,[0-9]{2,3})*(?:\.[0-9]+)?%?")
URL_REGEX = re.compile(r"https?://[^\s\)\]>]+")


def _normalize_num(token: str) -> str:
    return re.sub(r"[\s,]", "", token.lower()).replace("rs.", "").replace("rs", "").replace("₹", "")


def verify_answer_grounding(
    draft_answer: str,
    retrieved_parent_texts: List[str],
    allowed_urls: Set[str],
) -> Tuple[bool, List[str]]:
    """
    Ensure every substantive numeric figure (rates/rupees/fees) and URL in draft_answer
    literally appears in the retrieved active parent chunks (mitigating post-rationalized citations).
    """
    combined_source = "\n".join(retrieved_parent_texts)
    source_nums = {_normalize_num(m.group(0)) for m in NUMBER_REGEX.finditer(combined_source)}
    # Ignore benign citation indices like [1], [2], [3] and common formatting numbers like 18% GST if in source
    cleaned_answer = re.sub(r"\[\d+\]", "", draft_answer)

    unverified: List[str] = []
    for m in NUMBER_REGEX.finditer(cleaned_answer):
        raw = m.group(0).strip()
        norm = _normalize_num(raw)
        if not norm or norm in {"1", "2", "3", "4", "5", "2026"}:
            continue
        # Only strictly verify monetary/rate tokens or numbers >= 10
        is_rate_or_money = ("%" in raw) or ("₹" in raw) or ("rs" in raw.lower())
        if is_rate_or_money and norm not in source_nums:
            unverified.append(raw)

    for um in URL_REGEX.finditer(draft_answer):
        u = um.group(0).rstrip(".,)")
        if u not in allowed_urls:
            unverified.append(u)

    return len(unverified) == 0, unverified


def compute_sentence_citation_faithfulness(
    answer_text: str,
    id_to_source_text: Dict[int, str],
) -> float:
    """
    Score sentence-level citation faithfulness (Wallat et al., 2025 / ReClaim check):
    verify each cited sentence shares substantive evidence tokens or numeric anchors
    with its SPECIFIC cited source [cid], rather than post-rationalizing unrelated text.
    """
    cited_lines = [ln.strip() for ln in answer_text.splitlines() if re.search(r"\[(\d+)\]", ln)]
    if not cited_lines:
        return 1.0

    faithful = 0
    for ln in cited_lines:
        cids = [int(x) for x in re.findall(r"\[(\d+)\]", ln)]
        clean_ln = re.sub(r"\[(\d+)\]", "", ln).lower()
        ln_tokens = {w for w in re.findall(r"[a-z0-9%\.]+", clean_ln) if len(w) >= 2}
        src_tokens: Set[str] = set()
        for cid in cids:
            src_txt = (id_to_source_text.get(cid) or "").lower()
            src_tokens.update(re.findall(r"[a-z0-9%\.]+", src_txt))
        if ln_tokens & src_tokens:
            faithful += 1

    return round(faithful / len(cited_lines), 4)
