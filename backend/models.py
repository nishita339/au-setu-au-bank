"""Data models for AU-Setu documents, chunks, chat responses, and audit trails."""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class SourceDocument:
    doc_id: str
    url: str
    canonical_url: str
    title: str
    doc_type: str  # "html" | "pdf" | "branch_locator"
    status: str  # "active" | "quarantined" | "branch_sql"
    effective_date: Optional[str]
    content_hash: str
    fetched_at: str
    quarantine_reason: str = ""
    raw_text: str = ""


@dataclass
class ParentSection:
    parent_id: str
    doc_id: str
    url: str
    title: str
    section_heading: str
    effective_date: Optional[str]
    full_text: str
    footnotes: str = ""
    is_table: bool = False


@dataclass
class ChildChunk:
    chunk_id: str
    parent_id: str
    doc_id: str
    url: str
    title: str
    effective_date: Optional[str]
    text: str
    status: str = "active"


@dataclass
class Citation:
    id: int
    title: str
    url: str
    effective_date: Optional[str]
    snippet: str


@dataclass
class ChatResponse:
    answer: str
    route: str  # "grounded_answer" | "clarify_or_conflict" | "abstain_escalate" | "safety_blocked"
    language: str
    citations: List[Citation] = field(default_factory=list)
    escalation_options: List[Dict[str, str]] = field(default_factory=list)
    follow_ups: List[str] = field(default_factory=list)
    pii_redacted: bool = False
    cache_hit: str = "none"  # "none" | "exact_faq" | "semantic"
    latency_ms: float = 0.0
    estimated_cost_inr: float = 0.0
    faithfulness_score: float = 1.0
    audit_id: str = ""
    model_version: str = "au-setu-v1"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
