---
title: AU-Setu — AU Bank AI Search
emoji: 🔍
colorFrom: purple
colorTo: red
sdk: docker
app_port: 8000
pinned: false
---

# AU-Setu — Citation-First, Multilingual Conversational Search Assistant (AUreka 2026 Theme 1)

**Submitted By:** Nishita Singh (`Rajasthan Technical University, Kota`)  
**Track:** AUreka by AU Small Finance Bank — **Theme 1: AI Discovery Challenge**

---

## Overview & Key Capabilities
**AU-Setu** solves information discovery across AU Small Finance Bank's **1,300+ public web pages & schedules (`au.bank.in`)** with verifiable sentence-level citations, multilingual **English / Hindi (हिंदी) / Hinglish** support, voice I/O, strict read-only banking safety, and zero-conflict Shadow DOM embedding.

### Core Modules
1. **Compliant Ingestion & `/old/` Quarantine (`backend/ingestion/`)**
   - `crawler.py`: Honors `robots.txt` per User-Agent, prioritizes product/interest-rate URLs from `sitemap-index.xml` / `sitemap.xml`, skips marketing blog essays (`blog-sitemap.xml`), resolves `301`/`302` redirects & `<link rel="canonical">`, sends `If-None-Match` (`ETag`) / `If-Modified-Since` (`304`), and deduplicates via `SHA-256`.
   - `parser.py`: Cleans `<main>` HTML (drops nav/header/footer CTA noise) and parses PyMuPDF tables into Parent-Child rows preserving `w.e.f.` dates & `18% GST` footnotes. Quarantines `/old/` archive schedules (`2017`/`2019`) and separates `locate.au.bank.in` into a branch SQL table.
   - `live_sync.py`: Syncs live pages directly from `https://www.au.bank.in` into the knowledge store.
2. **Multilingual NLU, Dense LSI Vector Retrieval & Reranking (`backend/retrieval/`)**
   - `normalizer.py`: Auto-detects user language (`en`, `hinglish`, `hi`, `mr`, `gu`, `ta`, `bn`), repairs Romanized Hinglish typos (`balnce`, `savng`, `chrg`), maps Indic banking anchors, and resolves multi-turn pronoun carryover (`its`, `ispe`, `that`).
   - `hybrid_store.py` & `pg_redis_adapter.py`: Thread-safe SQLite WAL + In-Memory Hot LRU Cache (`1,024` entries) + 3-way hybrid retrieval combining **BM25** + **character n-gram TF-IDF** + **TruncatedSVD (LSI) Dense Semantic Vector Embeddings**, fused via **Reciprocal Rank Fusion (RRF)** and re-ranked by a **Cross-Feature Reranker**, with optional `PostgreSQL pgvector` & `Redis` drivers.
3. **LangGraph Agentic Workflow, Deep Learning Safety & MLOps (`backend/engine/`, `backend/safety/`, `backend/observability/`)**
   - `agent_graph.py`: Compiled **LangGraph `StateGraph`** orchestrating conditional nodes and **LangChain `@tool`** invocations (`au_hybrid_policy_search`, `au_branch_sql_locator`, `au_official_escalation_channels`) with deterministic verification routing.
   - `intent_classifier.py` & `guardrail.py`: Soft-voting ensemble combining a **Deep Multi-Layer Perceptron Neural Network (`MLPClassifier`, 64->32 ReLU, Adam)** + **Balanced Logistic Regression** over word & char TF-IDF features, paired with regex/Base64 guardrails and official support handoffs.
   - `llm_adapter.py` & `verifier.py`: `gemini`, `groq` (+ Whisper ASR), `openai`, and `bedrock` adapters protected by an **LLM Circuit Breaker & bounded concurrency semaphore**, automatic deterministic offline fallback, and strict numeric/URL + sentence-level citation verification.
   - `metrics.py`: Live MLOps telemetry exporting `/v1/metrics` JSON and `/metrics` **Prometheus** metrics (latency `p50/p95/p99`, in-flight concurrency, cache-tier hit ratio, circuit breaker trips, faithfulness).
4. **FastAPI Backend, Embeddable Widget & Admin Console (`backend/app.py`, `widget/`, `demo/`)**
   - **FastAPI + Uvicorn ASGI** backend with Pydantic v2 schema validation, GZip compression, interactive Swagger docs (`/docs`), OpenAPI contract (`/v1/openapi.json`), and async SSE streaming (`/v1/chat/stream`).
   - Clean AU Bank Search Portal (`/`) with automatic language response matching, voice input/output, drop-in Shadow DOM `<au-setu-assistant>` Web Component (`/widget/au-setu-widget.js`), and MLOps/Conflict/Audit Admin Console (`/admin`).

---

## Quick Start (FastAPI + Local Development)
```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run unit & integration tests (includes FastAPI TestClient & ML classifier tests)
python -m unittest discover -s tests -v

# 3. Run reproducible Section 6 Benchmark & generate report
python -m eval.run_benchmark

# 4. Run 8-worker concurrency load test
python -m eval.load_test --requests 80 --workers 8

# 5. Start FastAPI server (Swagger UI at http://127.0.0.1:8000/docs)
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```
Open:
- **Customer AI Search Portal & Floating Widget:** `http://127.0.0.1:8000/`
- **Admin Control, Conflict Queue & Audit Console:** `http://127.0.0.1:8000/admin`
- **OpenAPI Spec:** `http://127.0.0.1:8000/v1/openapi.json`

---

## Cost-Safe AWS Deployment (`ap-south-1` Mumbai Serverless)
Designed per the official **AUreka AWS User Guide** ($100 budget, zero OpenSearch Serverless/NAT Gateway/EKS idle burn):
- Serverless **AWS Lambda + HTTP API Gateway** ([deploy/aws_sam_template.yaml](deploy/aws_sam_template.yaml), [deploy/lambda_handler.py](deploy/lambda_handler.py)) with `ap-south-1` IAM Role + AWS Bedrock on-demand / Parameter Store `SecureString` secrets + 7-day CloudWatch log retention.
- Optional **Docker Compose** (`postgres` `pgvector/pgvector:pg16` + `redis:7-alpine`): `docker compose up --build`.
