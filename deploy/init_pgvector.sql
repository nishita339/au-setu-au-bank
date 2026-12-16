-- AU-Setu Production PostgreSQL + pgvector + BM25/tsvector Schema
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    status TEXT NOT NULL,
    effective_date TEXT,
    content_hash TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    quarantine_reason TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS parent_sections (
    parent_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    section_heading TEXT NOT NULL,
    effective_date TEXT,
    full_text TEXT NOT NULL,
    footnotes TEXT DEFAULT '',
    is_table BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS child_chunks (
    chunk_id TEXT PRIMARY KEY,
    parent_id TEXT NOT NULL REFERENCES parent_sections(parent_id) ON DELETE CASCADE,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    effective_date TEXT,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    embedding vector(1024),
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);

CREATE INDEX IF NOT EXISTS idx_child_chunks_tsv ON child_chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS idx_child_chunks_vec ON child_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents (status);
