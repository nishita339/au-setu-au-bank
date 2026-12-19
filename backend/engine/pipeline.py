"""End-to-end LangGraph + LangChain agentic RAG pipeline with caching and MLOps audit logging."""

import time
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from backend.engine.agent_graph import build_au_agent_graph
from backend.models import ChatResponse, Citation
from backend.observability.metrics import METRICS
from backend.retrieval.hybrid_store import HybridKnowledgeStore
from backend.safety.intent_classifier import get_intent_classifier


class AUAssistantPipeline:
    """Orchestrates LangGraph StateGraph routing, deep-ML safety, hybrid retrieval, verification, and audit logs."""

    def __init__(self, store: HybridKnowledgeStore) -> None:
        self.store = store
        get_intent_classifier()  # Warm Deep MLP + LogisticRegression ensemble at startup
        self.workflow = build_au_agent_graph(self.store, self._record_audit)

    def handle_query(
        self,
        query: str,
        history: Optional[List[Dict[str, str]]] = None,
        preferred_language: Optional[str] = None,
    ) -> ChatResponse:
        METRICS.begin_request()
        t0 = time.perf_counter()
        audit_id = f"aud_{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc).isoformat()
        cfg = self.store.get_active_config()
        try:
            final_state = self.workflow.invoke(
                {
                    "query": query,
                    "history": history,
                    "preferred_language": preferred_language,
                    "t0": t0,
                    "audit_id": audit_id,
                    "timestamp": now,
                    "cfg": cfg,
                    "tool_trace": [],
                }
            )
            return final_state["response"]
        except Exception:
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
            METRICS.end_request(
                route="error",
                language=preferred_language or "en",
                cache_hit="none",
                latency_ms=latency,
                pii_redacted=False,
                faithfulness_score=0.0,
                cost_inr=0.0,
                error=True,
            )
            raise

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
