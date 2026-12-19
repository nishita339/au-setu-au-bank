"""SQLite-backed Parent-Child hybrid retrieval store (BM25 + char n-gram cosine + RRF)."""

import json
import math
import os
import re
import sqlite3
import threading
import uuid
from collections import Counter, OrderedDict
from datetime import datetime, timezone
import hashlib
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import Normalizer

from backend.config import settings
from backend.ingestion.crawler import classify_url_policy, sha256_text
from backend.ingestion.parser import is_stale_year, parse_markdown_tables_and_sections
from backend.ingestion.seed_corpus import SEED_DOCUMENTS
from backend.models import ChildChunk, ParentSection, SourceDocument
from backend.retrieval.pg_redis_adapter import OptionalPgVectorMirror, OptionalRedisCache


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9\+]+", text.lower())


class HybridKnowledgeStore:
    """Persistent store holding ParentSections, ChildChunks, Branch SQL rows, Audit Logs, and Cache."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=10.0)
        self.conn.row_factory = sqlite3.Row
        try:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA busy_timeout=5000")
            self.conn.execute("PRAGMA temp_store=MEMORY")
        except Exception:
            pass
        self._hot_cache: OrderedDict[Tuple[str, str], Dict[str, Any]] = OrderedDict()
        self._hot_cache_max = 1024
        self.redis_cache = OptionalRedisCache(
            redis_url=os.getenv("REDIS_URL", ""),
            ttl_seconds=settings.cache_ttl_seconds,
        )
        self.pg_mirror = OptionalPgVectorMirror(database_url=os.getenv("DATABASE_URL", ""))
        self._init_schema()

        self._active_chunks: List[Dict[str, Any]] = []
        self._quarantined_chunks: List[Dict[str, Any]] = []
        self._bm25_idf: Dict[str, float] = {}
        self._bm25_avgdl: float = 1.0
        self._bm25_tfs: List[Counter] = []
        self._tfidf_vec: Optional[TfidfVectorizer] = None
        self._tfidf_matrix = None
        self._word_vec: Optional[TfidfVectorizer] = None
        self._svd: Optional[TruncatedSVD] = None
        self._svd_norm = Normalizer(copy=False)
        self._dense_embeddings: Optional[np.ndarray] = None

        if self._count_docs() == 0:
            self.ingest_seed_corpus()
        else:
            self.rebuild_indices()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS documents (
                doc_id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                canonical_url TEXT NOT NULL,
                title TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                status TEXT NOT NULL,
                effective_date TEXT,
                content_hash TEXT NOT NULL,
                fetched_at TEXT NOT NULL,
                quarantine_reason TEXT
            );
            CREATE TABLE IF NOT EXISTS parent_sections (
                parent_id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                section_heading TEXT NOT NULL,
                effective_date TEXT,
                full_text TEXT NOT NULL,
                footnotes TEXT,
                is_table INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS child_chunks (
                chunk_id TEXT PRIMARY KEY,
                parent_id TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                effective_date TEXT,
                text TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS branch_records (
                branch_id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                city TEXT NOT NULL,
                details TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS crawl_runs (
                run_id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                docs_active INTEGER NOT NULL,
                docs_quarantined INTEGER NOT NULL,
                docs_branch_sql INTEGER NOT NULL,
                errors_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_logs (
                audit_id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                query TEXT NOT NULL,
                normalized_query TEXT NOT NULL,
                language TEXT NOT NULL,
                route TEXT NOT NULL,
                citations_json TEXT NOT NULL,
                pii_redacted INTEGER NOT NULL,
                cache_hit TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                estimated_cost_inr REAL NOT NULL,
                model_version TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS response_cache (
                cache_key TEXT PRIMARY KEY,
                query_text TEXT NOT NULL,
                index_version TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS config_versions (
                version_id TEXT PRIMARY KEY,
                index_version TEXT NOT NULL,
                prompt_version TEXT NOT NULL,
                active INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS feedback_logs (
                feedback_id TEXT PRIMARY KEY,
                audit_id TEXT NOT NULL,
                helpful INTEGER NOT NULL,
                comment TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )
        if cur.execute("SELECT COUNT(*) FROM config_versions").fetchone()[0] == 0:
            cur.execute(
                "INSERT INTO config_versions VALUES (?, ?, ?, ?, ?)",
                ("v1", "idx-2026-11", "prompt-hierarchy-v1", 1, datetime.now(timezone.utc).isoformat()),
            )
        # Safe additive columns for conditional HTTP crawling
        existing_cols = {r["name"] for r in cur.execute("PRAGMA table_info(documents)").fetchall()}
        if "etag" not in existing_cols:
            cur.execute("ALTER TABLE documents ADD COLUMN etag TEXT DEFAULT ''")
        if "last_modified" not in existing_cols:
            cur.execute("ALTER TABLE documents ADD COLUMN last_modified TEXT DEFAULT ''")
        self.conn.commit()

    def _count_docs(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])

    def get_active_config(self) -> Dict[str, str]:
        with self._lock:
            row = self.conn.execute("SELECT * FROM config_versions WHERE active=1 LIMIT 1").fetchone()
        if not row:
            return {"version_id": "v1", "index_version": "idx-2026-11", "prompt_version": "prompt-hierarchy-v1"}
        return dict(row)

    def rollback_config(self, target_version: str = "v1") -> Dict[str, str]:
        with self._lock:
            cur = self.conn.cursor()
            exists = cur.execute("SELECT * FROM config_versions WHERE version_id=?", (target_version,)).fetchone()
            if not exists:
                cur.execute(
                    "INSERT INTO config_versions VALUES (?, ?, ?, ?, ?)",
                    (target_version, "idx-2026-11", f"prompt-{target_version}", 0, datetime.now(timezone.utc).isoformat()),
                )
            cur.execute("UPDATE config_versions SET active=0")
            cur.execute("UPDATE config_versions SET active=1 WHERE version_id=?", (target_version,))
            self.conn.commit()
        return self.get_active_config()

    def ingest_seed_corpus(self) -> Dict[str, Any]:
        """Ingest curated AU Bank seed corpus with /old/ quarantine and branch SQL separation."""
        now = datetime.now(timezone.utc).isoformat()
        cur = self.conn.cursor()
        cur.execute("DELETE FROM documents")
        cur.execute("DELETE FROM parent_sections")
        cur.execute("DELETE FROM child_chunks")
        cur.execute("DELETE FROM branch_records")

        active_cnt = quarantined_cnt = branch_cnt = 0

        for item in SEED_DOCUMENTS:
            url = item["url"]
            status, reason = classify_url_policy(url)
            eff = item.get("effective_date")
            if status == "active" and is_stale_year(eff):
                status = "quarantined"
                reason = f"Stale effective_date ({eff}) quarantined"

            content_hash = sha256_text(item["markdown"])
            doc = SourceDocument(
                doc_id=item["doc_id"],
                url=url,
                canonical_url=url,
                title=item["title"],
                doc_type=item["doc_type"],
                status=status,
                effective_date=eff,
                content_hash=content_hash,
                fetched_at=now,
                quarantine_reason=reason,
            )
            cur.execute(
                """
                INSERT INTO documents (
                    doc_id, url, canonical_url, title, doc_type, status,
                    effective_date, content_hash, fetched_at, quarantine_reason, etag, last_modified
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.doc_id, doc.url, doc.canonical_url, doc.title, doc.doc_type,
                    doc.status, doc.effective_date, doc.content_hash, doc.fetched_at,
                    doc.quarantine_reason, "", "",
                ),
            )

            if status == "branch_sql":
                branch_cnt += 1
                for idx, ln in enumerate(item["markdown"].splitlines()):
                    if ln.strip().startswith("-"):
                        city = "kota" if "kota" in ln.lower() else ("jaipur" if "jaipur" in ln.lower() else "rajasthan")
                        cur.execute(
                            "INSERT INTO branch_records VALUES (?, ?, ?, ?)",
                            (f"{doc.doc_id}_b{idx}", url, city, ln.lstrip("- ").strip()),
                        )
                continue

            if status == "quarantined":
                quarantined_cnt += 1
            else:
                active_cnt += 1

            parents, children = parse_markdown_tables_and_sections(
                doc_id=doc.doc_id,
                url=url,
                title=doc.title,
                markdown_text=item["markdown"],
                effective_date=eff,
                status=status,
            )
            for p in parents:
                cur.execute(
                    "INSERT INTO parent_sections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (p.parent_id, p.doc_id, p.url, p.title, p.section_heading,
                     p.effective_date, p.full_text, p.footnotes, int(p.is_table)),
                )
            for c in children:
                cur.execute(
                    "INSERT INTO child_chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (c.chunk_id, c.parent_id, c.doc_id, c.url, c.title, c.effective_date, c.text, c.status),
                )

        run_id = f"crawl_{uuid.uuid4().hex[:8]}"
        cur.execute(
            "INSERT INTO crawl_runs VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, now, active_cnt, quarantined_cnt, branch_cnt, "[]"),
        )
        cur.execute("DELETE FROM response_cache")
        self.conn.commit()
        self.rebuild_indices()
        return {
            "run_id": run_id,
            "timestamp": now,
            "docs_active": active_cnt,
            "docs_quarantined": quarantined_cnt,
            "docs_branch_sql": branch_cnt,
        }

    def rebuild_indices(self) -> None:
        """Build BM25 + character n-gram TF-IDF indices over active child chunks."""
        rows = self.conn.execute("SELECT * FROM child_chunks").fetchall()
        self._active_chunks = [dict(r) for r in rows if r["status"] == "active"]
        self._quarantined_chunks = [dict(r) for r in rows if r["status"] == "quarantined"]

        n_docs = max(1, len(self._active_chunks))
        df: Counter = Counter()
        self._bm25_tfs = []
        lengths: List[int] = []

        for ch in self._active_chunks:
            toks = _tokenize(ch["text"])
            lengths.append(len(toks))
            tf = Counter(toks)
            self._bm25_tfs.append(tf)
            for term in tf.keys():
                df[term] += 1

        self._bm25_avgdl = sum(lengths) / max(1, len(lengths))
        self._bm25_idf = {
            t: math.log(1 + (n_docs - freq + 0.5) / (freq + 0.5))
            for t, freq in df.items()
        }

        if self._active_chunks:
            corpus_texts = [c["text"] for c in self._active_chunks]
            self._tfidf_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
            self._tfidf_matrix = self._tfidf_vec.fit_transform(corpus_texts)

            # Build dense latent semantic vector space (LSI / TruncatedSVD + L2 normalize)
            self._word_vec = TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True, stop_words="english")
            word_mat = self._word_vec.fit_transform(corpus_texts)
            max_comp = min(96, max(1, word_mat.shape[0] - 1), max(1, word_mat.shape[1] - 1))
            if max_comp >= 2:
                self._svd = TruncatedSVD(n_components=max_comp, random_state=42)
                dense_raw = self._svd.fit_transform(word_mat).astype(np.float32)
                self._dense_embeddings = self._svd_norm.fit_transform(dense_raw)
            else:
                self._svd = None
                self._dense_embeddings = None
        else:
            self._tfidf_vec = None
            self._tfidf_matrix = None
            self._word_vec = None
            self._svd = None
            self._dense_embeddings = None

    def hybrid_search(self, query: str, top_k: int = 5) -> Dict[str, Any]:
        """Run 3-way BM25 + Char-Subword TF-IDF + Dense SVD-LSI Vector Search with RRF & Feature Reranking."""
        if not self._active_chunks:
            return {"results": [], "quarantined_matches": []}

        q_toks = _tokenize(query)
        k1, b = 1.5, 0.75
        bm25_scores: List[float] = []

        for tf in self._bm25_tfs:
            dl = sum(tf.values()) or 1
            score = 0.0
            for qt in q_toks:
                if qt not in tf:
                    continue
                idf = self._bm25_idf.get(qt, 0.0)
                f = tf[qt]
                score += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * dl / max(1.0, self._bm25_avgdl)))
            bm25_scores.append(score)

        if self._tfidf_vec is not None and self._tfidf_matrix is not None:
            q_vec = self._tfidf_vec.transform([query])
            subword_scores = cosine_similarity(q_vec, self._tfidf_matrix).flatten().tolist()
        else:
            subword_scores = [0.0] * len(self._active_chunks)

        if self._word_vec is not None and self._svd is not None and self._dense_embeddings is not None:
            q_w = self._word_vec.transform([query])
            q_dense = self._svd_norm.transform(self._svd.transform(q_w).astype(np.float32))[0]
            dense_scores = np.clip(self._dense_embeddings @ q_dense, -1.0, 1.0).tolist()
        else:
            dense_scores = list(subword_scores)

        bm25_order = sorted(range(len(bm25_scores)), key=lambda i: bm25_scores[i], reverse=True)
        subword_order = sorted(range(len(subword_scores)), key=lambda i: subword_scores[i], reverse=True)
        dense_order = sorted(range(len(dense_scores)), key=lambda i: dense_scores[i], reverse=True)

        bm25_rank = {idx: r + 1 for r, idx in enumerate(bm25_order)}
        subword_rank = {idx: r + 1 for r, idx in enumerate(subword_order)}
        dense_rank = {idx: r + 1 for r, idx in enumerate(dense_order)}

        q_tok_set = set(q_toks)
        q_meaningful = {t for t in q_tok_set if len(t) > 2 and t not in {"what", "how", "when", "which", "does", "for", "the", "and", "with", "bank", "small", "finance"}}
        max_bm25 = max(bm25_scores) if max(bm25_scores) > 0 else 1.0
        fused = []
        for idx, ch in enumerate(self._active_chunks):
            rrf = (
                1.0 / (60 + bm25_rank[idx])
                + 1.0 / (60 + subword_rank[idx])
                + 1.0 / (60 + dense_rank[idx])
            )
            ch_toks = set(_tokenize(ch["text"]))
            title_toks = set(_tokenize(ch.get("title", "")))
            overlap_ratio = len(q_tok_set & ch_toks) / max(1, len(q_tok_set))
            title_ratio = len(q_meaningful & title_toks) / max(1, len(q_meaningful)) if q_meaningful else 0.0
            is_structured = 1.0 if (";" in ch["text"] and ":" in ch["text"]) else 0.0
            rerank_score = (
                0.38 * (rrf * 20.0)
                + 0.22 * max(0.0, float(dense_scores[idx]))
                + 0.16 * (bm25_scores[idx] / max_bm25)
                + 0.10 * overlap_ratio
                + 0.10 * title_ratio
                + 0.04 * is_structured
            )
            fused.append({
                "chunk": ch,
                "bm25_raw": round(bm25_scores[idx], 4),
                "semantic_raw": round(max(subword_scores[idx], float(dense_scores[idx])), 4),
                "dense_raw": round(float(dense_scores[idx]), 4),
                "rrf_score": round(rrf, 6),
                "rerank_score": round(rerank_score, 4),
            })

        fused.sort(key=lambda x: (x["rerank_score"], x["rrf_score"]), reverse=True)
        top_items = fused[:top_k]

        # Attach full ParentSections for top matches
        parent_ids = list(dict.fromkeys(item["chunk"]["parent_id"] for item in top_items))
        parents_map: Dict[str, Dict[str, Any]] = {}
        if parent_ids:
            placeholders = ",".join("?" for _ in parent_ids)
            with self._lock:
                rows = self.conn.execute(
                    f"SELECT * FROM parent_sections WHERE parent_id IN ({placeholders})", parent_ids
                ).fetchall()
            for row in rows:
                parents_map[row["parent_id"]] = dict(row)

        for item in top_items:
            item["parent"] = parents_map.get(item["chunk"]["parent_id"], {})

        # Check if query hits any quarantined /old/ document (for conflict transparency)
        q_set = set(q_toks)
        quarantined_hits = []
        for qch in self._quarantined_chunks:
            overlap = len(q_set & set(_tokenize(qch["text"])))
            if overlap >= 2:
                quarantined_hits.append({
                    "title": qch["title"],
                    "url": qch["url"],
                    "effective_date": qch["effective_date"],
                })

        return {"results": top_items, "quarantined_matches": quarantined_hits}

    def lookup_branches(self, query: str) -> List[Dict[str, str]]:
        with self._lock:
            rows = self.conn.execute("SELECT * FROM branch_records").fetchall()
        q_low = query.lower()
        matched = [dict(r) for r in rows if r["city"] in q_low or any(w in r["details"].lower() for w in _tokenize(q_low) if len(w) > 3)]
        return matched or [dict(r) for r in rows[:3]]

    def make_cache_key(self, cache_text: str) -> str:
        return hashlib.sha256(cache_text.encode("utf-8")).hexdigest()

    def clear_caches(self) -> None:
        with self._lock:
            self._hot_cache.clear()
            self.conn.execute("DELETE FROM response_cache")
            self.conn.commit()

    def get_cache_with_tier(self, query_key: str, index_version: str) -> Tuple[Optional[Dict[str, Any]], str]:
        mem_key = (index_version, query_key)
        with self._lock:
            hit = self._hot_cache.get(mem_key)
            if hit is not None:
                self._hot_cache.move_to_end(mem_key)
                return dict(hit), "exact_faq_hot"

        if self.redis_cache.enabled:
            cached = self.redis_cache.get_exact(query_key, index_version)
            if cached:
                with self._lock:
                    self._hot_cache[mem_key] = dict(cached)
                    if len(self._hot_cache) > self._hot_cache_max:
                        self._hot_cache.popitem(last=False)
                return cached, "redis_exact"

        with self._lock:
            row = self.conn.execute(
                "SELECT response_json FROM response_cache WHERE cache_key=? AND index_version=?",
                (query_key, index_version),
            ).fetchone()
        if row:
            parsed = json.loads(row["response_json"])
            with self._lock:
                self._hot_cache[mem_key] = dict(parsed)
                if len(self._hot_cache) > self._hot_cache_max:
                    self._hot_cache.popitem(last=False)
            return parsed, "exact_faq"
        return None, "none"

    def get_cache(self, query_key: str, index_version: str) -> Optional[Dict[str, Any]]:
        data, _ = self.get_cache_with_tier(query_key, index_version)
        return data

    def set_cache(self, query_key: str, query_text: str, index_version: str, response_dict: Dict[str, Any]) -> None:
        mem_key = (index_version, query_key)
        with self._lock:
            self._hot_cache[mem_key] = dict(response_dict)
            self._hot_cache.move_to_end(mem_key)
            if len(self._hot_cache) > self._hot_cache_max:
                self._hot_cache.popitem(last=False)
        if self.redis_cache.enabled:
            self.redis_cache.set_exact(query_key, index_version, response_dict)
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO response_cache VALUES (?, ?, ?, ?, ?)",
                (query_key, query_text, index_version, json.dumps(response_dict), datetime.now(timezone.utc).isoformat()),
            )
            self.conn.commit()

    def get_known_crawl_metadata(self) -> Dict[str, Dict[str, str]]:
        """Return existing URL -> {etag, last_modified, content_hash} map for conditional crawling."""
        rows = self.conn.execute("SELECT url, canonical_url, etag, last_modified, content_hash FROM documents").fetchall()
        meta: Dict[str, Dict[str, str]] = {}
        for r in rows:
            entry = {
                "etag": r["etag"] or "",
                "last_modified": r["last_modified"] or "",
                "content_hash": r["content_hash"] or "",
            }
            meta[r["url"]] = entry
            meta[r["canonical_url"]] = entry
        return meta

    def upsert_crawled_documents(
        self,
        crawled_docs: List[Dict[str, Any]],
        errors: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Incrementally upsert live-crawled HTML/PDF documents, skipping unchanged SHA-256 hashes."""
        now = datetime.now(timezone.utc).isoformat()
        cur = self.conn.cursor()
        inserted = 0
        updated = 0
        skipped_unchanged = 0
        mirrored_payload: List[Dict[str, Any]] = []

        for item in crawled_docs:
            doc_id = item["doc_id"]
            content_hash = item["content_hash"]
            existing = cur.execute(
                "SELECT doc_id, content_hash, status FROM documents WHERE doc_id=? OR (canonical_url=? AND doc_id NOT LIKE '%_2026')",
                (doc_id, item["canonical_url"]),
            ).fetchone()

            if existing and existing["content_hash"] == content_hash and existing["status"] == item["status"]:
                skipped_unchanged += 1
                continue

            if existing:
                doc_id = existing["doc_id"]
                cur.execute("DELETE FROM parent_sections WHERE doc_id=?", (doc_id,))
                cur.execute("DELETE FROM child_chunks WHERE doc_id=?", (doc_id,))
                cur.execute("DELETE FROM branch_records WHERE branch_id LIKE ?", (f"{doc_id}_%",))
                updated += 1
            else:
                inserted += 1

            cur.execute(
                """
                INSERT OR REPLACE INTO documents (
                    doc_id, url, canonical_url, title, doc_type, status,
                    effective_date, content_hash, fetched_at, quarantine_reason, etag, last_modified
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    item["url"],
                    item["canonical_url"],
                    item["title"],
                    item["doc_type"],
                    item["status"],
                    item.get("effective_date"),
                    content_hash,
                    now,
                    item.get("quarantine_reason", ""),
                    item.get("etag", ""),
                    item.get("last_modified", ""),
                ),
            )
            mirrored_payload.append({**item, "doc_id": doc_id, "fetched_at": now})

            if item["status"] == "branch_sql":
                city = (item.get("city") or "india").lower()
                for idx, ln in enumerate(item["markdown"].splitlines()):
                    clean = ln.strip()
                    if clean and len(clean) > 12:
                        cur.execute(
                            "INSERT OR REPLACE INTO branch_records VALUES (?, ?, ?, ?)",
                            (f"{doc_id}_b{idx}", item["url"], city, clean.lstrip("- ").strip()),
                        )
                continue

            parents, children = parse_markdown_tables_and_sections(
                doc_id=doc_id,
                url=item["canonical_url"],
                title=item["title"],
                markdown_text=item["markdown"],
                effective_date=item.get("effective_date"),
                status=item["status"],
            )
            for p in parents:
                cur.execute(
                    "INSERT INTO parent_sections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        p.parent_id, p.doc_id, p.url, p.title, p.section_heading,
                        p.effective_date, p.full_text, p.footnotes, int(p.is_table),
                    ),
                )
            for c in children:
                cur.execute(
                    "INSERT INTO child_chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (c.chunk_id, c.parent_id, c.doc_id, c.url, c.title, c.effective_date, c.text, c.status),
                )

        if inserted or updated:
            self._hot_cache.clear()
            cur.execute("DELETE FROM response_cache")

        active_cnt = sum(1 for d in crawled_docs if d["status"] == "active")
        quarantined_cnt = sum(1 for d in crawled_docs if d["status"] == "quarantined")
        branch_cnt = sum(1 for d in crawled_docs if d["status"] == "branch_sql")
        cur.execute(
            "INSERT INTO crawl_runs VALUES (?, ?, ?, ?, ?, ?)",
            (f"crawl_{uuid.uuid4().hex[:8]}", now, active_cnt, quarantined_cnt, branch_cnt, json.dumps(errors or [])),
        )
        self.conn.commit()

        if mirrored_payload and self.pg_mirror.enabled:
            self.pg_mirror.mirror_documents(mirrored_payload)

        if inserted or updated:
            self.rebuild_indices()

        return {
            "inserted": inserted,
            "updated": updated,
            "skipped_unchanged": skipped_unchanged,
            "active_chunks": len(self._active_chunks),
        }

    def get_conflicts(self) -> List[Dict[str, Any]]:
        """Detect stale/conflicting policy documents overlapping active documents."""
        rows = [dict(r) for r in self.conn.execute("SELECT * FROM documents").fetchall()]
        active_docs = [d for d in rows if d["status"] == "active"]
        quarantined_docs = [d for d in rows if d["status"] == "quarantined"]

        conflicts: List[Dict[str, Any]] = []
        stop = {"bank", "small", "finance", "schedule", "charges", "service", "fees", "au"}
        for qd in quarantined_docs:
            q_toks = {t for t in _tokenize(qd["title"] + " " + qd["url"]) if len(t) > 2 and t not in stop}
            best_active = None
            best_overlap = 0
            for ad in active_docs:
                a_toks = {t for t in _tokenize(ad["title"] + " " + ad["url"]) if len(t) > 2 and t not in stop}
                ov = len(q_toks & a_toks)
                if ov > best_overlap:
                    best_overlap = ov
                    best_active = ad
            conflicts.append(
                {
                    "quarantined_doc_id": qd["doc_id"],
                    "quarantined_title": qd["title"],
                    "quarantined_url": qd["url"],
                    "quarantined_effective_date": qd["effective_date"] or "Legacy",
                    "reason": qd.get("quarantine_reason", ""),
                    "superseded_by_title": best_active["title"] if best_active and best_overlap >= 1 else "Quarantined (No Active Pair)",
                    "superseded_by_url": best_active["url"] if best_active and best_overlap >= 1 else "",
                    "superseded_by_date": best_active["effective_date"] if best_active and best_overlap >= 1 else "",
                }
            )
        return conflicts

    def semantic_cache_lookup(self, query_text: str, index_version: str, threshold: float = 0.94) -> Optional[Dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT query_text, response_json FROM response_cache WHERE index_version=? ORDER BY created_at DESC LIMIT 150",
                (index_version,),
            ).fetchall()
        if not rows:
            return None
        corpus = [r["query_text"] for r in rows] + [query_text]
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 4)).fit_transform(corpus)
        sims = cosine_similarity(vec[-1], vec[:-1]).flatten()
        best_idx = int(np.argmax(sims))
        if sims[best_idx] >= threshold:
            return json.loads(rows[best_idx]["response_json"])
        return None

    def log_audit(self, record: Dict[str, Any]) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO audit_logs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record["audit_id"], record["timestamp"], record["query"], record["normalized_query"],
                    record["language"], record["route"], json.dumps(record["citations"]),
                    int(record["pii_redacted"]), record["cache_hit"], record["latency_ms"],
                    record["estimated_cost_inr"], record["model_version"],
                ),
            )
            self.conn.commit()

    def record_feedback(self, audit_id: str, helpful: bool, comment: str = "") -> Dict[str, Any]:
        fb_id = f"fb_{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self.conn.execute(
                "INSERT INTO feedback_logs VALUES (?, ?, ?, ?, ?)",
                (fb_id, audit_id, int(bool(helpful)), comment[:300], now),
            )
            self.conn.commit()
        return {"feedback_id": fb_id, "audit_id": audit_id, "helpful": bool(helpful)}

    def get_admin_status(self) -> Dict[str, Any]:
        with self._lock:
            docs = [dict(r) for r in self.conn.execute("SELECT * FROM documents").fetchall()]
            runs = [dict(r) for r in self.conn.execute("SELECT * FROM crawl_runs ORDER BY started_at DESC LIMIT 5").fetchall()]
            audits = [dict(r) for r in self.conn.execute("SELECT * FROM audit_logs ORDER BY timestamp DESC LIMIT 15").fetchall()]
            total_cost = self.conn.execute("SELECT COALESCE(SUM(estimated_cost_inr), 0) FROM audit_logs").fetchone()[0]
            fb_total = int(self.conn.execute("SELECT COUNT(*) FROM feedback_logs").fetchone()[0])
            fb_up = int(self.conn.execute("SELECT COUNT(*) FROM feedback_logs WHERE helpful=1").fetchone()[0])
        return {
            "config": self.get_active_config(),
            "documents": docs,
            "quarantined_docs": [d for d in docs if d["status"] == "quarantined"],
            "conflicts": self.get_conflicts(),
            "crawl_runs": runs,
            "recent_audits": audits,
            "total_estimated_cost_inr": round(float(total_cost), 4),
            "active_chunk_count": len(self._active_chunks),
            "feedback_summary": {
                "total": fb_total,
                "helpful": fb_up,
                "csat_pct": round((fb_up / fb_total) * 100.0, 1) if fb_total else 100.0,
            },
            "drivers": {
                "sqlite": "active",
                "redis_cache": "active" if self.redis_cache.enabled else "fallback_sqlite",
                "postgres_pgvector": "active" if self.pg_mirror.enabled else "fallback_sqlite",
            },
            "ml_stack": {
                "orchestration": "LangGraph StateGraph + LangChain @tool Workflow",
                "retrieval": "BM25 + Char-Subword TF-IDF + SVD-LSI Dense Embeddings (RRF + Cross-Feature Reranker)",
                "dense_embedding_dim": int(self._dense_embeddings.shape[1]) if self._dense_embeddings is not None else 0,
                "safety_classifier": "Deep Learning MLP (64-32 ReLU) + LogisticRegression Soft-Voting Ensemble",
                "citation_verifier": "Deterministic Numeric/URL Gate + Sentence-Level Attribution Check",
            },
        }
