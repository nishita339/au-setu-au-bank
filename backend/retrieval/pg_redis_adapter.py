"""Optional production PostgreSQL (pgvector + tsvector) and Redis cache adapters."""

import hashlib
import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger("au_setu.pg_redis")


class OptionalRedisCache:
    """2-tier Redis cache adapter that degrades cleanly to SQLite when Redis is disabled."""

    def __init__(self, redis_url: str = "", ttl_seconds: int = 86400) -> None:
        self.redis_url = redis_url.strip()
        self.ttl_seconds = ttl_seconds
        self.client = None
        if self.redis_url:
            try:
                import redis  # type: ignore

                self.client = redis.Redis.from_url(self.redis_url, decode_responses=True, socket_timeout=1.5)
                self.client.ping()
                logger.info("Connected to Redis cache backend.")
            except Exception as exc:
                logger.warning("Redis unavailable (%s); falling back to SQLite cache.", exc)
                self.client = None

    @property
    def enabled(self) -> bool:
        return self.client is not None

    def get_exact(self, query_key: str, index_version: str) -> Optional[Dict[str, Any]]:
        if not self.client:
            return None
        try:
            key = f"ausetu:{index_version}:{hashlib.sha256(query_key.encode('utf-8')).hexdigest()}"
            raw = self.client.get(key)
            return json.loads(raw) if raw else None
        except Exception:
            return None

    def set_exact(self, query_key: str, index_version: str, payload: Dict[str, Any]) -> None:
        if not self.client:
            return
        try:
            key = f"ausetu:{index_version}:{hashlib.sha256(query_key.encode('utf-8')).hexdigest()}"
            self.client.setex(key, self.ttl_seconds, json.dumps(payload))
        except Exception:
            pass


class OptionalPgVectorMirror:
    """Optional PostgreSQL + pgvector mirror for cloud/Docker deployments."""

    def __init__(self, database_url: str = "") -> None:
        self.database_url = database_url.strip()
        self.conn = None
        if self.database_url:
            try:
                import psycopg  # type: ignore

                self.conn = psycopg.connect(self.database_url, autocommit=True)
                logger.info("Connected to PostgreSQL pgvector store.")
            except Exception as exc:
                logger.warning("Postgres unavailable (%s); continuing with SQLite hybrid store.", exc)
                self.conn = None

    @property
    def enabled(self) -> bool:
        return self.conn is not None

    def mirror_documents(self, docs: List[Dict[str, Any]]) -> int:
        if not self.conn or not docs:
            return 0
        count = 0
        try:
            with self.conn.cursor() as cur:
                for d in docs:
                    cur.execute(
                        """
                        INSERT INTO documents (doc_id, url, canonical_url, title, doc_type, status, effective_date, content_hash, fetched_at, quarantine_reason)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (doc_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            effective_date = EXCLUDED.effective_date,
                            content_hash = EXCLUDED.content_hash,
                            fetched_at = EXCLUDED.fetched_at,
                            quarantine_reason = EXCLUDED.quarantine_reason
                        """,
                        (
                            d["doc_id"],
                            d["url"],
                            d["canonical_url"],
                            d["title"],
                            d["doc_type"],
                            d["status"],
                            d.get("effective_date"),
                            d["content_hash"],
                            d["fetched_at"],
                            d.get("quarantine_reason", ""),
                        ),
                    )
                    count += 1
        except Exception as exc:
            logger.warning("Postgres document mirror error: %s", exc)
        return count
