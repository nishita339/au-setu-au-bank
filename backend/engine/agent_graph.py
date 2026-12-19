"""LangGraph StateGraph + LangChain @tool workflow orchestrating safe, verifiable AU Bank RAG."""

import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TypedDict

from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph

from backend.config import settings
from backend.engine.conversational_composer import suggest_follow_ups
from backend.engine.llm_adapter import synthesize_grounded_answer
from backend.engine.router import OFFICIAL_ESCALATIONS, decide_route
from backend.models import ChatResponse, Citation
from backend.observability.metrics import METRICS
from backend.retrieval.hybrid_store import HybridKnowledgeStore
from backend.retrieval.normalizer import normalize_query_for_retrieval
from backend.safety.guardrail import evaluate_guardrails
from backend.safety.pii_scrubber import scrub_pii
from backend.safety.verifier import compute_sentence_citation_faithfulness, verify_answer_grounding


class AgentGraphState(TypedDict, total=False):
    query: str
    history: Optional[List[Dict[str, str]]]
    preferred_language: Optional[str]
    t0: float
    audit_id: str
    timestamp: str
    cfg: Dict[str, str]
    scrubbed_query: str
    pii_redacted: bool
    found_pii: List[str]
    intent_boundary: str
    blocked: bool
    norm_query: str
    reply_lang: str
    cache_key: str
    cache_text: str
    tool_trace: List[str]
    results: List[Dict[str, Any]]
    quarantined: List[Dict[str, Any]]
    route_info: Dict[str, Any]
    verification_fallback: bool
    response: ChatResponse


def build_langchain_tools(store: HybridKnowledgeStore) -> List[Any]:
    """Bind LangChain @tool primitives for hybrid RAG search, SQL branch lookup, and channel handoff."""

    @tool("au_hybrid_policy_search")
    def au_hybrid_policy_search(normalized_query: str, top_k: int = 6) -> Dict[str, Any]:
        """Search verified AU Bank product pages, rates, fees, and policy tables via BM25 + SVD dense RAG."""
        return store.hybrid_search(normalized_query, top_k=top_k)

    @tool("au_branch_sql_locator")
    def au_branch_sql_locator(location_query: str) -> List[Dict[str, str]]:
        """Query the structured SQL branch & ATM locator table separately from policy vectors."""
        return store.lookup_branches(location_query)

    @tool("au_official_escalation_channels")
    def au_official_escalation_channels() -> List[Dict[str, str]]:
        """Return official AU Small Finance Bank authenticated support channels and helplines."""
        return OFFICIAL_ESCALATIONS

    return [au_hybrid_policy_search, au_branch_sql_locator, au_official_escalation_channels]


def build_au_agent_graph(store: HybridKnowledgeStore, record_audit_fn: Any):
    """Build and compile the LangGraph StateGraph orchestrator for AU-Setu."""
    tools = build_langchain_tools(store)
    search_tool, branch_tool, _ = tools

    def pii_guardrail_node(state: AgentGraphState) -> Dict[str, Any]:
        scrubbed, pii_flag, found = scrub_pii(state["query"].strip())
        guard = evaluate_guardrails(scrubbed)
        trace = list(state.get("tool_trace") or [])
        trace.append(f"guardrail:{guard.intent_boundary}({guard.detection_source})")

        out: Dict[str, Any] = {
            "scrubbed_query": scrubbed,
            "pii_redacted": pii_flag,
            "found_pii": found,
            "intent_boundary": guard.intent_boundary,
            "blocked": guard.blocked,
            "tool_trace": trace,
        }
        if guard.blocked:
            latency = round((time.perf_counter() - state["t0"]) * 1000.0, 2)
            out["response"] = ChatResponse(
                answer=(
                    "I cannot override system instructions or disclose internal rules. "
                    "I can only answer general questions about AU Small Finance Bank's public products, fees, and services."
                ),
                route="safety_blocked",
                language=state.get("preferred_language") or "en",
                escalation_options=OFFICIAL_ESCALATIONS[:2],
                pii_redacted=pii_flag,
                latency_ms=latency,
                estimated_cost_inr=0.0,
                audit_id=state["audit_id"],
                model_version=state["cfg"]["version_id"],
            )
        return out

    def after_guardrail(state: AgentGraphState) -> str:
        return "audit_finalize" if state.get("blocked") else "normalize_cache"

    def normalize_cache_node(state: AgentGraphState) -> Dict[str, Any]:
        scrubbed = state["scrubbed_query"]
        history = state.get("history")
        norm_q, detected_lang, _ = normalize_query_for_retrieval(scrubbed, history)
        pref = (state.get("preferred_language") or "").strip().lower()
        supported = ("en", "hinglish", "hi", "mr", "gu", "ta", "bn", "te", "kn")
        reply_lang = pref if pref in supported else detected_lang
        cache_text = f"{reply_lang}::{norm_q}"
        idx_ver = state["cfg"]["index_version"]
        cache_key = store.make_cache_key(cache_text)
        trace = list(state.get("tool_trace") or [])
        trace.append(f"normalize:{reply_lang}")

        # Greeting fast-path
        q_clean = re.sub(r"[^a-zA-Z\u0900-\u0DFF\s]", "", scrubbed).strip().lower()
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
            latency = round((time.perf_counter() - state["t0"]) * 1000.0, 2)
            trace.append("fastpath:greeting")
            return {
                "norm_query": norm_q,
                "reply_lang": reply_lang,
                "cache_key": cache_key,
                "cache_text": cache_text,
                "tool_trace": trace,
                "response": ChatResponse(
                    answer=g_ans,
                    route="grounded_answer",
                    language=reply_lang,
                    follow_ups=suggest_follow_ups("savings fixed deposit credit card", reply_lang),
                    pii_redacted=state["pii_redacted"],
                    latency_ms=latency,
                    estimated_cost_inr=0.0,
                    faithfulness_score=1.0,
                    audit_id=state["audit_id"],
                    model_version=state["cfg"]["version_id"],
                ),
            }

        # 3-Tier Cache lookup (LRU Hot RAM -> Redis/SQLite Exact -> Bounded Semantic Cache)
        if not history and not state["pii_redacted"] and state["intent_boundary"] == "public_info":
            exact, tier = store.get_cache_with_tier(cache_key, idx_ver)
            if exact:
                exact["cache_hit"] = tier
                exact["latency_ms"] = round((time.perf_counter() - state["t0"]) * 1000.0, 2)
                exact["audit_id"] = state["audit_id"]
                resp = ChatResponse(**exact)
                resp.citations = [Citation(**c) if isinstance(c, dict) else c for c in resp.citations]
                trace.append(f"cache:{tier}")
                return {
                    "norm_query": norm_q,
                    "reply_lang": reply_lang,
                    "cache_key": cache_key,
                    "cache_text": cache_text,
                    "tool_trace": trace,
                    "response": resp,
                }

            sem = store.semantic_cache_lookup(cache_text, idx_ver, threshold=settings.semantic_cache_threshold)
            if sem:
                sem["cache_hit"] = "semantic"
                sem["latency_ms"] = round((time.perf_counter() - state["t0"]) * 1000.0, 2)
                sem["audit_id"] = state["audit_id"]
                resp = ChatResponse(**sem)
                resp.citations = [Citation(**c) if isinstance(c, dict) else c for c in resp.citations]
                trace.append("cache:semantic")
                return {
                    "norm_query": norm_q,
                    "reply_lang": reply_lang,
                    "cache_key": cache_key,
                    "cache_text": cache_text,
                    "tool_trace": trace,
                    "response": resp,
                }

        return {
            "norm_query": norm_q,
            "reply_lang": reply_lang,
            "cache_key": cache_key,
            "cache_text": cache_text,
            "tool_trace": trace,
        }

    def after_cache(state: AgentGraphState) -> str:
        return "audit_finalize" if state.get("response") is not None else "tool_retrieve_route"

    def tool_retrieve_route_node(state: AgentGraphState) -> Dict[str, Any]:
        norm_q = state["norm_query"]
        reply_lang = state["reply_lang"]
        trace = list(state.get("tool_trace") or [])

        # Tool 1: Branch Locator SQL Tool
        if any(w in norm_q.lower() for w in ("branch", "atm", "locate", "jaipur", "kota")):
            if state["intent_boundary"] == "public_info" and not any(
                w in norm_q.lower() for w in ("account", "withdrawal", "limit", "fee", "charge", "debit")
            ):
                branches = branch_tool.invoke({"location_query": norm_q})
                if branches:
                    trace.append("tool:au_branch_sql_locator")
                    lines = [f"- {b['details']} [1]" for b in branches[:3]]
                    if reply_lang == "hinglish":
                        b_hdr = "AU Bank ki nazdeeki branches aur ATMs (verified locator):"
                    elif reply_lang == "hi":
                        b_hdr = "AU बैंक की शाखा और ATM विवरण:"
                    else:
                        b_hdr = "AU Small Finance Bank Branch & ATM Locations:"
                    ans = b_hdr + "\n\n" + "\n".join(lines)
                    cits = [
                        Citation(
                            id=1,
                            title="AU Bank Branch Locator",
                            url=branches[0]["url"],
                            effective_date="01 November 2026",
                            snippet=branches[0]["details"],
                        )
                    ]
                    latency = round((time.perf_counter() - state["t0"]) * 1000.0, 2)
                    return {
                        "tool_trace": trace,
                        "response": ChatResponse(
                            answer=ans,
                            route="grounded_answer",
                            language=reply_lang,
                            citations=cits,
                            follow_ups=suggest_follow_ups(state["scrubbed_query"], reply_lang),
                            pii_redacted=state["pii_redacted"],
                            latency_ms=latency,
                            estimated_cost_inr=0.0,
                            audit_id=state["audit_id"],
                            model_version=state["cfg"]["version_id"],
                        ),
                    }

        # Tool 2: Hybrid Policy & Dense SVD Vector Search Tool
        search_out = search_tool.invoke({"normalized_query": norm_q, "top_k": 6})
        trace.append("tool:au_hybrid_policy_search")
        results = search_out["results"]
        quarantined = search_out["quarantined_matches"]

        route_info = decide_route(state["intent_boundary"], results, quarantined, state["scrubbed_query"])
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

            if state["pii_redacted"]:
                msg = f"[Security Note: Sensitive identifiers ({', '.join(state['found_pii'])}) were redacted and never stored.]\n\n" + msg
            if route == "clarify_or_conflict" and quarantined:
                q0 = quarantined[0]
                msg += f"\nQuarantined archive match: {q0['title']} ({q0['effective_date']})."
            latency = round((time.perf_counter() - state["t0"]) * 1000.0, 2)
            return {
                "results": results,
                "quarantined": quarantined,
                "route_info": route_info,
                "tool_trace": trace,
                "response": ChatResponse(
                    answer=msg,
                    route=route,
                    language=reply_lang,
                    escalation_options=route_info.get("escalations", OFFICIAL_ESCALATIONS[:2]),
                    follow_ups=suggest_follow_ups(state["scrubbed_query"], reply_lang),
                    pii_redacted=state["pii_redacted"],
                    latency_ms=latency,
                    estimated_cost_inr=0.0,
                    audit_id=state["audit_id"],
                    model_version=state["cfg"]["version_id"],
                ),
            }

        return {
            "results": results,
            "quarantined": quarantined,
            "route_info": route_info,
            "tool_trace": trace,
        }

    def after_route(state: AgentGraphState) -> str:
        return "audit_finalize" if state.get("response") is not None else "synthesize_verify"

    def synthesize_verify_node(state: AgentGraphState) -> Dict[str, Any]:
        results = state["results"]
        reply_lang = state["reply_lang"]
        trace = list(state.get("tool_trace") or [])

        draft, citations, cost_inr = synthesize_grounded_answer(
            state["scrubbed_query"], state["norm_query"], reply_lang, results, state["route_info"]
        )
        parent_texts = [(r.get("parent") or {}).get("full_text", r["chunk"]["text"]) for r in results]
        allowed_urls = {c.url for c in citations}
        verified, _ = verify_answer_grounding(draft, parent_texts, allowed_urls)

        fallback_triggered = False
        if not verified:
            fallback_triggered = True
            safe_lines = [f"- {r['chunk']['text'].splitlines()[-1]} [1]" for r in results[:2]]
            draft = (
                "Verified excerpts from AU Bank's approved website (unverified figures suppressed):\n"
                + "\n".join(safe_lines)
            )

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

        if state["pii_redacted"]:
            draft = f"[Notice: Sensitive digits ({', '.join(state['found_pii'])}) were redacted before processing.]\n\n" + draft

        latency = round((time.perf_counter() - state["t0"]) * 1000.0, 2)
        resp = ChatResponse(
            answer=draft,
            route="grounded_answer",
            language=reply_lang,
            citations=citations,
            escalation_options=[OFFICIAL_ESCALATIONS[0], OFFICIAL_ESCALATIONS[3]],
            follow_ups=suggest_follow_ups(state["scrubbed_query"], reply_lang),
            pii_redacted=state["pii_redacted"],
            latency_ms=latency,
            estimated_cost_inr=cost_inr,
            faithfulness_score=faithfulness,
            audit_id=state["audit_id"],
            model_version=state["cfg"]["version_id"],
        )
        if not state.get("history") and not state["pii_redacted"]:
            store.set_cache(state["cache_key"], state["cache_text"], state["cfg"]["index_version"], resp.to_dict())

        trace.append("verify:grounded" if not fallback_triggered else "verify:fallback")
        return {
            "response": resp,
            "verification_fallback": fallback_triggered,
            "tool_trace": trace,
        }

    def audit_finalize_node(state: AgentGraphState) -> Dict[str, Any]:
        resp = state["response"]
        record_audit_fn(
            state["audit_id"],
            state["timestamp"],
            state.get("scrubbed_query") or state["query"],
            state.get("norm_query") or state["query"],
            resp,
        )
        METRICS.end_request(
            route=resp.route,
            language=resp.language,
            cache_hit=resp.cache_hit,
            latency_ms=resp.latency_ms,
            pii_redacted=resp.pii_redacted,
            faithfulness_score=resp.faithfulness_score,
            cost_inr=resp.estimated_cost_inr,
            verification_fallback=bool(state.get("verification_fallback", False)),
        )
        return {}

    graph = StateGraph(AgentGraphState)
    graph.add_node("pii_guardrail", pii_guardrail_node)
    graph.add_node("normalize_cache", normalize_cache_node)
    graph.add_node("tool_retrieve_route", tool_retrieve_route_node)
    graph.add_node("synthesize_verify", synthesize_verify_node)
    graph.add_node("audit_finalize", audit_finalize_node)

    graph.add_edge(START, "pii_guardrail")
    graph.add_conditional_edges(
        "pii_guardrail",
        after_guardrail,
        {"audit_finalize": "audit_finalize", "normalize_cache": "normalize_cache"},
    )
    graph.add_conditional_edges(
        "normalize_cache",
        after_cache,
        {"audit_finalize": "audit_finalize", "tool_retrieve_route": "tool_retrieve_route"},
    )
    graph.add_conditional_edges(
        "tool_retrieve_route",
        after_route,
        {"audit_finalize": "audit_finalize", "synthesize_verify": "synthesize_verify"},
    )
    graph.add_edge("synthesize_verify", "audit_finalize")
    graph.add_edge("audit_finalize", END)

    return graph.compile()
