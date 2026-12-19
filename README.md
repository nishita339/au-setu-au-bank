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
   - `hybrid_store.py` & `pg_redis_adapter.py`: Thread-safe 3-way hybrid retrieval combining **BM25** + **character n-gram TF-IDF** + **TruncatedSVD (LSI) Dense Semantic Vector Embeddings**, fused via **Reciprocal Rank Fusion (RRF)** and re-ranked by a **Cross-Feature Reranker** (`rerank_score`), with optional `PostgreSQL pgvector` & `Redis` drivers and 2-tier exact + semantic caching.
3. **Layered ML Safety, 3-Way Router & Citation Verification (`backend/safety/`, `backend/engine/`)**
   - `pii_scrubber.py`: Masks Aadhaar, PAN, card numbers, CVV, PIN, and OTPs **before** synthesis or audit logging.
   - `intent_classifier.py` & `guardrail.py`: Combines deterministic regex/Base64 decoding with a supervised **Word+Char TF-IDF Logistic Regression Intent & Jailbreak Classifier** (`public_info`, `personal_action`, `financial_advice`, `injection`), preventing false refusals while handing off personal actions to **AU 0101 App**, **Video Banking (8 AM–8 PM)**, and **1800 1200 1200 / 1800 1200 1500**.
   - `conversational_composer.py` & `llm_adapter.py`: Entity-filtered natural Markdown synthesis in the user's detected language, plus live `gemini`, `groq` (+ Whisper ASR), `openai`, and `bedrock` adapters with automatic deterministic fallback.
   - `verifier.py`: Deterministic verification gate confirming every number, `%` rate, and URL exists verbatim in retrieved parent sources, plus sentence-level citation faithfulness scoring.
4. **FastAPI Backend, Embeddable Widget & Admin Console (`backend/app.py`, `widget/`, `demo/`)**
   - **FastAPI + Uvicorn ASGI** backend with Pydantic v2 schema validation, interactive Swagger docs (`/docs`), OpenAPI contract (`/v1/openapi.json`), and async SSE streaming (`/v1/chat/stream`).
   - Clean AU Bank Search Portal (`/`) with automatic language response matching, voice input/output, drop-in Shadow DOM `<au-setu-assistant>` Web Component (`/widget/au-setu-widget.js`), and Admin Conflict/Audit Console (`/admin`).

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
