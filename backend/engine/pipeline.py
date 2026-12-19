"""End-to-end 8-step query pipeline with 2-tier caching and immutable audit logging."""

import hashlib
import time
import uuid
from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.engine.conversational_composer import suggest_follow_ups
from backend.engine.llm_adapter import synthesize_grounded_answer
from backend.engine.router import OFFICIAL_ESCALATIONS, decide_route
from backend.models import ChatResponse, Citation
from backend.retrieval.hybrid_store import HybridKnowledgeStore
from backend.retrieval.normalizer import normalize_query_for_retrieval
from backend.safety.guardrail import evaluate_guardrails
from backend.safety.pii_scrubber import scrub_pii
from backend.safety.verifier import compute_sentence_citation_faithfulness, verify_answer_grounding


class AUAssistantPipeline:
    """Orchestrates safety, Hinglish normalization, hybrid retrieval, grounding verification, and audit logs."""

    def __init__(self, store: HybridKnowledgeStore) -> None:
        self.store = store

    def handle_query(
        self,
        query: str,
        history: Optional[List[Dict[str, str]]] = None,
        preferred_language: Optional[str] = None,
    ) -> ChatResponse:
        t0 = time.perf_counter()
        audit_id = f"aud_{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc).isoformat()
        cfg = self.store.get_active_config()
        idx_ver = cfg["index_version"]

        # Step 1: Pre-LLM PII scrub (never log or cache unredacted sensitive identifiers)
        scrubbed_query, pii_redacted, found_pii = scrub_pii(query.strip())

        # Step 2: Balanced Prompt-Injection & Boundary Check
        guard = evaluate_guardrails(scrubbed_query)
        if guard.blocked:
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
            resp = ChatResponse(
                answer=(
                    "I cannot override system instructions or disclose internal rules. "
                    "I can only answer general questions about AU Small Finance Bank's public products, fees, and services."
                ),
                route="safety_blocked",
                language=preferred_language or "en",
                escalation_options=OFFICIAL_ESCALATIONS[:2],
                pii_redacted=pii_redacted,
                latency_ms=latency,
                estimated_cost_inr=0.0,
                audit_id=audit_id,
                model_version=cfg["version_id"],
            )
            self._record_audit(audit_id, now, scrubbed_query, scrubbed_query, resp)
            return resp

        # Step 3: Multilingual Repair + Language Detection + Multi-turn Context
        norm_query, detected_lang, used_context = normalize_query_for_retrieval(scrubbed_query, history)
        pref = (preferred_language or "").strip().lower()
        supported_langs = ("en", "hinglish", "hi", "mr", "gu", "ta", "bn", "te", "kn")
        reply_lang = pref if pref in supported_langs else detected_lang
        cache_text = f"{reply_lang}::{norm_query}"

        # Fast-path conversational greetings & capability queries
        q_clean = re.sub(r"[^a-zA-Z\u0900-\u0DFF\s]", "", scrubbed_query).strip().lower()
        greetings = {
            "hi", "hii", "hlo", "hello", "hey", "namaste", "namaskar", "नमस्ते",
            "good morning", "good afternoon", "good evening", "who are you",
            "what can you do", "help", "kya kar sakte ho", "kaise ho", "hi there",
        }
        if q_clean in greetings:
            if reply_lang == "hi":
                g_ans = (
                    "नमस्ते! मैं **AU-Setu** हूँ — AU स्मॉल फाइनेंस बैंक की आधिकारिक वेबसाइट जानकारी के लिए आपका सहायक।\n\n"
                    "आप मुझसे **बचत व चालू खाता (Savings/Current), FD व RD ब्याज दरें, क्रेडिट व डेबिट कार्ड शुल्क, होम/पर्सनल/गोल्ड लोन, UPI/NEFT/RTGS, Video KYC और शाखाओं** के बारे में पूछ सकते हैं।"
                )
            elif reply_lang == "hinglish":
                g_ans = (
                    "Namaste! Main **AU-Setu** hoon — AU Small Finance Bank ki official website jankari ke liye aapka assistant.\n\n"
                    "Aap mujhse **Savings/Current Account, FD/RD interest rates, Credit & Debit Card fees, Home/Personal/Gold Loan, UPI/NEFT/RTGS, Video KYC ya Branches** ke baare mein pooch sakte hain."
                )
            else:
                g_ans = (
                    "Hello! I'm **AU-Setu**, your assistant for AU Small Finance Bank's public website (`au.bank.in`).\n\n"
                    "You can ask me about **Savings & Current Accounts, FD & RD interest rates, Credit & Debit Card charges, Home/Personal/Car/Gold Loans, UPI/NEFT/RTGS, Video KYC, Lockers, or AU Bank Branches**."
                )
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
            resp = ChatResponse(
                answer=g_ans,
                route="grounded_answer",
                language=reply_lang,
                follow_ups=suggest_follow_ups("savings fixed deposit credit card", reply_lang),
                pii_redacted=pii_redacted,
                latency_ms=latency,
                estimated_cost_inr=0.0,
                faithfulness_score=1.0,
                audit_id=audit_id,
                model_version=cfg["version_id"],
            )
            self._record_audit(audit_id, now, scrubbed_query, norm_query, resp)
            return resp

        # Step 4: 2-Tier Cache Lookup (only for single-turn public queries without PII)
        cache_key = hashlib.sha256(cache_text.encode()).hexdigest()
        if not history and not pii_redacted and guard.intent_boundary == "public_info":
            exact = self.store.get_cache(cache_key, idx_ver)
            if exact:
                exact["cache_hit"] = "exact_faq"
                exact["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                exact["audit_id"] = audit_id
                resp = ChatResponse(**exact)
                resp.citations = [Citation(**c) if isinstance(c, dict) else c for c in resp.citations]
                self._record_audit(audit_id, now, scrubbed_query, norm_query, resp)
                return resp

            sem = self.store.semantic_cache_lookup(cache_text, idx_ver, threshold=settings.semantic_cache_threshold)
            if sem:
                sem["cache_hit"] = "semantic"
                sem["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                sem["audit_id"] = audit_id
                resp = ChatResponse(**sem)
                resp.citations = [Citation(**c) if isinstance(c, dict) else c for c in resp.citations]
                self._record_audit(audit_id, now, scrubbed_query, norm_query, resp)
                return resp

        # Branch Locator SQL Check (kept separate from policy vector index)
        if any(w in norm_query.lower() for w in ("branch", "atm", "locate", "jaipur", "kota")):
            branches = self.store.lookup_branches(norm_query)
            if branches and guard.intent_boundary == "public_info" and not any(
                w in norm_query.lower() for w in ("account", "withdrawal", "limit", "fee", "charge", "debit")
            ):
                lines = [f"- {b['details']} [1]" for b in branches[:3]]
                if reply_lang == "hinglish":
                    b_hdr = "AU Bank ki nazdeeki branches aur ATMs (verified locator):"
                elif reply_lang == "hi":
                    b_hdr = "AU बैंक की शाखा और ATM विवरण:"
                else:
                    b_hdr = "AU Small Finance Bank Branch & ATM Locations:"
                ans = b_hdr + "\n\n" + "\n".join(lines)
                cits = [Citation(id=1, title="AU Bank Branch Locator", url=branches[0]["url"], effective_date="01 November 2026", snippet=branches[0]["details"])]
                latency = round((time.perf_counter() - t0) * 1000.0, 2)
                resp = ChatResponse(
                    answer=ans, route="grounded_answer", language=reply_lang, citations=cits,
                    follow_ups=suggest_follow_ups(scrubbed_query, reply_lang),
                    pii_redacted=pii_redacted, latency_ms=latency, estimated_cost_inr=0.0,
                    audit_id=audit_id, model_version=cfg["version_id"],
                )
                self._record_audit(audit_id, now, scrubbed_query, norm_query, resp)
                return resp

        # Step 5: Hybrid Retrieval (BM25 + char n-gram cosine + RRF)
        search_out = self.store.hybrid_search(norm_query, top_k=6)
        results = search_out["results"]
        quarantined = search_out["quarantined_matches"]

        # Step 6: 3-Way Uncertainty & Conflict Router
        route_info = decide_route(guard.intent_boundary, results, quarantined, scrubbed_query)
        route = route_info["route"]

        if route != "grounded_answer":
            esc_list = route_info.get("escalations", OFFICIAL_ESCALATIONS[:2])
            esc_summary = " | ".join(f"{e['label']}: {e['detail']}" for e in esc_list)
            if route == "clarify_or_conflict" and reply_lang == "hinglish":
                msg = f"Sirf purana archive document match hua, isliye active 2026 fee quote nahi kiya gaya.\nOfficial Channels: {esc_summary}"
            elif route == "clarify_or_conflict" and reply_lang == "hi":
                msg = f"इस विषय पर केवल पुराना दस्तावेज़ मिला, इसलिए सक्रिय 2026 शुल्क नहीं दिखाया गया है।\nआधिकारिक माध्यम: {esc_summary}"
            elif route == "abstain_escalate" and reply_lang == "hinglish":
                msg = (
                    "Yeh request aapke personal bank account ya card action se judi hai, jise yeh public search assistant access nahi kar sakta. "
                    f"Kripya in official channels ka upyog karein:\n{esc_summary}"
                )
            elif route == "abstain_escalate" and reply_lang == "hi":
                msg = (
                    "यह अनुरोध आपके व्यक्तिगत बैंक खाते या लेनदेन से जुड़ा है, जिसे यह पब्लिक असिस्टेंट एक्सेस नहीं कर सकता। "
                    f"कृपया इन आधिकारिक माध्यमों का उपयोग करें:\n{esc_summary}"
                )
            else:
                msg = f"{route_info['reason']}\nOfficial Channels: {esc_summary}"

            if pii_redacted:
                msg = f"[Security Note: Sensitive identifiers ({', '.join(found_pii)}) were redacted and never stored.]\n\n" + msg
            if route == "clarify_or_conflict" and quarantined:
                q0 = quarantined[0]
                msg += f"\nQuarantined archive match: {q0['title']} ({q0['effective_date']})."
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
            resp = ChatResponse(
                answer=msg,
                route=route,
                language=reply_lang,
                escalation_options=route_info.get("escalations", OFFICIAL_ESCALATIONS[:2]),
                follow_ups=suggest_follow_ups(scrubbed_query, reply_lang),
                pii_redacted=pii_redacted,
                latency_ms=latency,
                estimated_cost_inr=0.0,
                audit_id=audit_id,
                model_version=cfg["version_id"],
            )
            self._record_audit(audit_id, now, scrubbed_query, norm_query, resp)
            return resp

        # Step 7: Grounded Synthesis + Deterministic Numeric/URL Verification Gate
        draft, citations, cost_inr = synthesize_grounded_answer(
            scrubbed_query, norm_query, reply_lang, results, route_info
        )
        parent_texts = [(r.get("parent") or {}).get("full_text", r["chunk"]["text"]) for r in results]
        allowed_urls = {c.url for c in citations}
        verified, unverified_tokens = verify_answer_grounding(draft, parent_texts, allowed_urls)

        if not verified:
            # Automatic deterministic fallback if LLM invented any figure or URL
            safe_lines = [f"- {r['chunk']['text'].splitlines()[-1]} [1]" for r in results[:2]]
            draft = (
                "Verified excerpts from AU Bank's approved website (unverified figures suppressed):\n"
                + "\n".join(safe_lines)
            )
            cost_inr = round(cost_inr, 5)

        url_to_parent: Dict[str, List[str]] = {}
        for r in results:
            u = r["chunk"]["url"]
            ptxt = (r.get("parent") or {}).get("full_text", r["chunk"]["text"])
            url_to_parent.setdefault(u, []).append(ptxt)
        id_to_source_text = {
            c.id: "\n".join(url_to_parent.get(c.url, [c.snippet]))
            for c in citations
        }
        faithfulness = compute_sentence_citation_faithfulness(draft, id_to_source_text)

        if pii_redacted:
            draft = f"[Notice: Sensitive digits ({', '.join(found_pii)}) were redacted before processing.]\n\n" + draft

        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        resp = ChatResponse(
            answer=draft,
            route="grounded_answer",
            language=reply_lang,
            citations=citations,
            escalation_options=[OFFICIAL_ESCALATIONS[0], OFFICIAL_ESCALATIONS[3]],
            follow_ups=suggest_follow_ups(scrubbed_query, reply_lang),
            pii_redacted=pii_redacted,
            latency_ms=latency,
            estimated_cost_inr=cost_inr,
            faithfulness_score=faithfulness,
            audit_id=audit_id,
            model_version=cfg["version_id"],
        )

        # Populate cache for clean public queries
        if not history and not pii_redacted:
            self.store.set_cache(cache_key, cache_text, idx_ver, resp.to_dict())

        self._record_audit(audit_id, now, scrubbed_query, norm_query, resp)
        return resp

    def _record_audit(
        self, audit_id: str, timestamp: str, query: str, norm_query: str, resp: ChatResponse
    ) -> None:
        self.store.log_audit({
            "audit_id": audit_id,
            "timestamp": timestamp,
            "query": query,
            "normalized_query": norm_query,
            "language": resp.language,
            "route": resp.route,
            "citations": [c.url if isinstance(c, Citation) else c["url"] for c in resp.citations],
            "pii_redacted": resp.pii_redacted,
            "cache_hit": resp.cache_hit,
            "latency_ms": resp.latency_ms,
            "estimated_cost_inr": resp.estimated_cost_inr,
            "model_version": resp.model_version,
        })
