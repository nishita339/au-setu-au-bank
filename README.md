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
2. **Multilingual NLU & Hybrid Retrieval (`backend/retrieval/`)**
   - `normalizer.py`: Repairs Romanized Hinglish typos (`balnce`, `savng`, `chrg`), maps Devanagari Hindi banking anchors (`बचत`, `ब्याज`, `शुल्क`, `दस्तावेज`), and resolves multi-turn pronoun carryover (`its`, `ispe`, `that`).
   - `hybrid_store.py` & `pg_redis_adapter.py`: Thread-safe `BM25` + `char_wb` TF-IDF cosine + RRF retrieval with optional `PostgreSQL pgvector + tsvector` & `Redis` adapters and 2-tier exact + semantic caching (`language`-isolated).
3. **Layered Safety, 3-Way Router & Verification (`backend/safety/`, `backend/engine/`)**
   - `pii_scrubber.py`: Masks Aadhaar, PAN, card numbers, CVV, PIN, and OTPs **before** synthesis or audit logging.
   - `guardrail.py`: False-refusal-balanced injection detection + personal action / financial advice boundary detection (`abstain_escalate` -> **AU 0101 App**, **Video Banking 8 AM–8 PM**, **1800 1200 1200 / 1800 1200 1500**).
   - `conversational_composer.py` & `llm_adapter.py`: Entity-filtered natural Markdown synthesis in **English, Hindi, and Hinglish**, plus live `gemini`, `groq` (+ Whisper ASR), `openai`, and `bedrock` adapters with automatic deterministic fallback.
   - `verifier.py`: Deterministic verification gate confirming every number, `%` rate, and URL exists verbatim in retrieved parent sources.
4. **Embeddable Widget, Search Portal & Admin Console (`widget/`, `demo/`, `backend/app.py`)**
   - Full AU Bank AI Search Portal (`/`) with hero search bar, language pills (`Auto | English | हिंदी | Hinglish`), SSE streaming (`/v1/chat/stream`), voice input/output, and one-click AI Engine modal.
   - Drop-in Shadow DOM `<au-setu-assistant>` Web Component (`/widget/au-setu-widget.js`) + Admin Control, Side-by-Side Policy Conflict Queue & RBI FREE-AI Audit Console (`/admin`).

---

## Quick Start (Local Zero-Install Mode)
```powershell
# 1. Run unit & integration tests
python -m unittest discover -s tests -v

# 2. Run reproducible Section 6 Benchmark & generate report
python -m eval.run_benchmark

# 3. Run 8-worker concurrency load test
python -m eval.load_test --requests 80 --workers 8

# 4. (Optional) Sync live pages from https://www.au.bank.in
python -m backend.ingestion.live_sync --max-urls 25

# 5. Start the live server
python -m backend.app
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
