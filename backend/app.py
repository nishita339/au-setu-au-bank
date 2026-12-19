"""FastAPI ASGI server, OpenAPI contract, SSE streaming, and static UI host for AU-Setu."""

import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import json
import os
import threading
import time
from typing import Any, Deque, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field
import uvicorn

from backend.config import settings
from backend.engine.llm_adapter import transcribe_audio_base64
from backend.engine.pipeline import AUAssistantPipeline
from backend.ingestion.crawler import CompliantSitemapCrawler
from backend.observability.metrics import METRICS
from backend.retrieval.hybrid_store import HybridKnowledgeStore

ROOT_DIR = os.path.dirname(os.path.dirname(__file__))


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Customer natural-language query in any language")
    history: Optional[List[Dict[str, str]]] = Field(default=None, description="Prior conversation turns")
    language: Optional[str] = Field(default=None, description="Optional override; auto-detected when omitted")


class VoiceRequest(BaseModel):
    transcript: Optional[str] = Field(default=None, description="Speech-to-text transcript")
    audio_base64: Optional[str] = Field(default=None, description="Base64 encoded audio clip for server ASR")
    mime_type: str = Field(default="audio/webm")
    history: Optional[List[Dict[str, str]]] = None
    language: Optional[str] = None


class FeedbackRequest(BaseModel):
    audit_id: str = Field(..., min_length=1)
    helpful: bool = True
    comment: str = ""


class CrawlRequest(BaseModel):
    mode: str = Field(default="seed", description="seed | live_sitemap | custom_urls")
    fetch: bool = False
    max_urls: int = Field(default=25, ge=1, le=200)
    base_url: str = "https://www.au.bank.in"
    urls: Optional[List[str]] = None


class RollbackRequest(BaseModel):
    version_id: str = "v1"


class ProviderRequest(BaseModel):
    provider: str = Field(default="offline", description="offline | gemini | groq | openai | bedrock")
    api_key: str = ""


class RateLimiter:
    def __init__(self, max_per_min: int = 60) -> None:
        self.max_per_min = max_per_min
        self.hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, ip: str) -> bool:
        now = time.time()
        with self._lock:
            q = self.hits[ip]
            while q and now - q[0] > 60.0:
                q.popleft()
            if len(q) >= self.max_per_min:
                return False
            q.append(now)
            return True


class AUSetuAppService:
    """Transport-agnostic service facade backing FastAPI routes and AWS Lambda handler."""

    def __init__(self, db_path: str = settings.db_path) -> None:
        self.store = HybridKnowledgeStore(db_path)
        self.pipeline = AUAssistantPipeline(self.store)
        self.crawler = CompliantSitemapCrawler()
        self.limiter = RateLimiter(settings.rate_limit_per_minute)
        self._scheduler_timer: Optional[threading.Timer] = None

    def start_scheduler(self) -> None:
        if settings.enable_scheduler and self._scheduler_timer is None:
            # Delay live crawl warmup slightly so first user request right after cold boot stays fast
            if self.store._count_docs() <= 15:
                warmup = threading.Timer(
                    25.0,
                    lambda: self.run_crawl({"mode": "live_sitemap", "fetch": True, "max_urls": 20, "skip_reseed": True}),
                )
                warmup.daemon = True
                warmup.start()
            self._schedule_next_crawl()

    def _schedule_next_crawl(self) -> None:
        interval_sec = max(60, settings.crawl_refresh_hours * 3600)

        def _run() -> None:
            try:
                self.run_crawl({"mode": "live_sitemap", "fetch": True, "max_urls": 25})
            finally:
                self._schedule_next_crawl()

        self._scheduler_timer = threading.Timer(interval_sec, _run)
        self._scheduler_timer.daemon = True
        self._scheduler_timer.start()

    def stop_scheduler(self) -> None:
        if self._scheduler_timer is not None:
            self._scheduler_timer.cancel()
            self._scheduler_timer = None

    def close(self) -> None:
        self.stop_scheduler()
        try:
            self.store.conn.close()
        except Exception:
            pass

    def run_crawl(self, body: Dict[str, Any]) -> Dict[str, Any]:
        mode = str(body.get("mode", "seed"))
        if mode == "custom_urls":
            urls = body.get("urls") or []
            fetched = self.crawler.fetch_and_parse_urls(
                urls,
                known_metadata=self.store.get_known_crawl_metadata(),
                max_fetch=int(body.get("max_urls", 25)),
            )
            upsert_res = self.store.upsert_crawled_documents(fetched["documents"], errors=fetched["errors"])
            return {"mode": mode, "fetch": fetched, "upsert": upsert_res}

        seed_res: Dict[str, Any] = {"skipped_reseed": True} if body.get("skip_reseed") else self.store.ingest_seed_corpus()
        if mode == "live_sitemap":
            from backend.ingestion.live_sync import PRIORITY_AU_BANK_URLS

            base_url = str(body.get("base_url", "https://www.au.bank.in"))
            max_urls = int(body.get("max_urls", 25))
            live = self.crawler.discover_sitemap_urls(base_url=base_url, max_urls=max_urls)
            seed_res["live_sitemap_probe"] = live
            seen = set()
            merged_urls = []
            for item in PRIORITY_AU_BANK_URLS + [x["url"] if isinstance(x, dict) else x for x in live.get("urls", [])]:
                if item not in seen:
                    seen.add(item)
                    merged_urls.append(item)
            merged_urls = merged_urls[:max_urls]
            if body.get("fetch", False) and merged_urls:
                fetched = self.crawler.fetch_and_parse_urls(
                    merged_urls,
                    known_metadata=self.store.get_known_crawl_metadata(),
                    max_fetch=max_urls,
                )
                upsert_res = self.store.upsert_crawled_documents(fetched["documents"], errors=fetched["errors"])
                seed_res["live_fetch"] = {
                    "fetched_count": fetched["fetched_count"],
                    "skipped_unchanged": fetched["skipped_unchanged"],
                    "errors": fetched["errors"],
                    "upsert": upsert_res,
                }
        return seed_res

    def health_payload(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "framework": "fastapi",
            "env": settings.app_env,
            "llm_provider": os.getenv("LLM_PROVIDER", settings.llm_provider),
            "has_gemini_key": bool(os.getenv("GEMINI_API_KEY", settings.gemini_api_key)),
            "has_groq_key": bool(os.getenv("GROQ_API_KEY", settings.groq_api_key)),
            "config": self.store.get_active_config(),
        }

    def dispatch_get(self, path: str) -> Tuple[int, str, Any]:
        """Compatibility helper for serverless Lambda and non-ASGI callers."""
        if path == "/v1/health":
            return 200, "json", self.health_payload()
        if path == "/v1/metrics":
            return 200, "json", METRICS.snapshot()
        if path == "/v1/openapi.json":
            return 200, "json", build_openapi_spec()
        if path == "/v1/admin/status":
            status = self.store.get_admin_status()
            status["observability"] = METRICS.snapshot()
            return 200, "json", status
        if path == "/v1/admin/conflicts":
            return 200, "json", {"conflicts": self.store.get_conflicts()}
        if path in ("/", "/demo"):
            return 200, "file", ("demo/index.html", "text/html; charset=utf-8")
        if path == "/admin":
            return 200, "file", ("demo/admin.html", "text/html; charset=utf-8")
        if path == "/widget/au-setu-widget.js":
            return 200, "file", ("widget/au-setu-widget.js", "application/javascript; charset=utf-8")
        return 404, "json", {"error": f"Unknown endpoint: {path}"}

    def dispatch_post(self, path: str, body: Dict[str, Any], client_ip: str = "127.0.0.1") -> Tuple[int, Dict[str, Any]]:
        if not self.limiter.allow(client_ip):
            return 429, {"error": "Rate limit exceeded. Please try again shortly."}

        if path == "/v1/chat":
            q = str(body.get("query", "")).strip()
            if not q:
                return 400, {"error": "query is required"}
            resp = self.pipeline.handle_query(
                query=q,
                history=body.get("history"),
                preferred_language=body.get("language"),
            )
            return 200, resp.to_dict()

        if path == "/v1/voice":
            transcript = str(body.get("transcript", "")).strip()
            asr_mode = "client_web_speech_or_text"
            if not transcript and body.get("audio_base64"):
                transcript, asr_mode = transcribe_audio_base64(
                    str(body.get("audio_base64", "")),
                    str(body.get("mime_type", "audio/webm")),
                )
            if not transcript:
                return 400, {
                    "error": "transcript or audio_base64 (with configured ASR) is required",
                    "asr_mode": asr_mode,
                }
            resp = self.pipeline.handle_query(
                query=transcript,
                history=body.get("history"),
                preferred_language=body.get("language"),
            )
            out = resp.to_dict()
            out["transcript"] = transcript
            out["asr_mode"] = asr_mode
            return 200, out

        if path == "/v1/feedback":
            audit_id = str(body.get("audit_id", "")).strip()
            if not audit_id:
                return 400, {"error": "audit_id is required"}
            return 200, self.store.record_feedback(
                audit_id=audit_id,
                helpful=bool(body.get("helpful", True)),
                comment=str(body.get("comment", "")),
            )

        if path == "/v1/admin/crawl":
            return 200, self.run_crawl(body)

        if path == "/v1/admin/rollback":
            target = str(body.get("version_id", "v1"))
            cfg = self.store.rollback_config(target)
            return 200, {"rolled_back_to": cfg}

        if path == "/v1/admin/provider":
            provider = str(body.get("provider", "offline")).strip().lower()
            if provider not in ("offline", "gemini", "groq", "openai", "bedrock"):
                return 400, {"error": "Unsupported provider"}
            api_key = str(body.get("api_key", "")).strip()
            os.environ["LLM_PROVIDER"] = provider
            if api_key:
                if provider == "gemini":
                    os.environ["GEMINI_API_KEY"] = api_key
                elif provider == "groq":
                    os.environ["GROQ_API_KEY"] = api_key
                elif provider == "openai":
                    os.environ["OPENAI_API_KEY"] = api_key
            self.store.clear_caches()
            return 200, {"llm_provider": provider, "key_configured": bool(api_key or provider == "offline")}

        return 404, {"error": f"Unknown endpoint: {path}"}

    def stream_chat_events(self, body: Dict[str, Any], client_ip: str = "127.0.0.1"):
        """Yield SSE (event_name, dict) tuples for real-time streaming responses."""
        if not self.limiter.allow(client_ip):
            yield "error", {"error": "Rate limit exceeded. Please try again shortly."}
            return
        q = str(body.get("query", "")).strip()
        if not q:
            yield "error", {"error": "query is required"}
            return

        yield "status", {"step": "normalizing", "label": "Checking guardrails & detecting query language..."}
        yield "status", {"step": "retrieving", "label": "Searching approved au.bank.in index & tables..."}
        resp = self.pipeline.handle_query(
            query=q,
            history=body.get("history"),
            preferred_language=body.get("language"),
        )
        yield "status", {"step": "verifying", "label": "Verifying numeric claims & source citations..."}

        words = resp.answer.split(" ")
        chunk_size = 3
        for idx in range(0, len(words), chunk_size):
            piece = (" " if idx > 0 else "") + " ".join(words[idx : idx + chunk_size])
            yield "token", {"text": piece}

        yield "done", resp.to_dict()


def build_openapi_spec() -> Dict[str, Any]:
    """Return OpenAPI 3.x schema directly from the FastAPI application."""
    return app.openapi()


def _client_ip(request: Request) -> str:
    return (request.client.host if request.client else None) or "127.0.0.1"


def create_app(db_path: str = settings.db_path) -> FastAPI:
    service = AUSetuAppService(db_path=db_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        service.start_scheduler()
        try:
            yield
        finally:
            service.close()

    fast_app = FastAPI(
        title="AU-Setu Conversational Search API",
        version="1.2.0",
        description=(
            "FastAPI-powered, citation-grounded multilingual RAG & ML safety assistant "
            "for AU Small Finance Bank's public website."
        ),
        lifespan=lifespan,
    )
    fast_app.state.service = service

    fast_app.add_middleware(GZipMiddleware, minimum_size=800)
    fast_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @fast_app.get("/", include_in_schema=False)
    @fast_app.get("/demo", include_in_schema=False)
    def serve_portal() -> FileResponse:
        path = os.path.join(ROOT_DIR, "demo", "index.html")
        return FileResponse(path, media_type="text/html; charset=utf-8")

    @fast_app.get("/admin", include_in_schema=False)
    def serve_admin() -> FileResponse:
        path = os.path.join(ROOT_DIR, "demo", "admin.html")
        return FileResponse(path, media_type="text/html; charset=utf-8")

    @fast_app.get("/widget/au-setu-widget.js", include_in_schema=False)
    def serve_widget() -> FileResponse:
        path = os.path.join(ROOT_DIR, "widget", "au-setu-widget.js")
        return FileResponse(path, media_type="application/javascript; charset=utf-8")

    @fast_app.get("/v1/health", tags=["System"])
    def health() -> Dict[str, Any]:
        return service.health_payload()

    @fast_app.get("/v1/metrics", tags=["Observability"])
    def inference_metrics() -> Dict[str, Any]:
        return METRICS.snapshot()

    @fast_app.get("/metrics", tags=["Observability"])
    def prometheus_metrics() -> PlainTextResponse:
        return PlainTextResponse(METRICS.to_prometheus(), media_type="text/plain; version=0.0.4")

    @fast_app.get("/v1/openapi.json", include_in_schema=False)
    def versioned_openapi() -> Dict[str, Any]:
        return fast_app.openapi()

    @fast_app.post("/v1/chat", tags=["Search & Chat"])
    def chat(req: ChatRequest, request: Request) -> JSONResponse:
        code, payload = service.dispatch_post("/v1/chat", req.model_dump(), _client_ip(request))
        if code >= 400:
            raise HTTPException(status_code=code, detail=payload.get("error", "Request failed"))
        return JSONResponse(status_code=code, content=payload)

    @fast_app.post("/v1/chat/stream", tags=["Search & Chat"])
    async def chat_stream(req: ChatRequest, request: Request) -> StreamingResponse:
        body = req.model_dump()
        ip = _client_ip(request)

        async def _sse_generator():
            for ev_name, ev_data in service.stream_chat_events(body, ip):
                frame = f"event: {ev_name}\ndata: {json.dumps(ev_data, ensure_ascii=False)}\n\n"
                yield frame
                if ev_name == "token":
                    await asyncio.sleep(0.015)

        return StreamingResponse(
            _sse_generator(),
            media_type="text/event-stream; charset=utf-8",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @fast_app.post("/v1/voice", tags=["Search & Chat"])
    def voice(req: VoiceRequest, request: Request) -> JSONResponse:
        code, payload = service.dispatch_post("/v1/voice", req.model_dump(), _client_ip(request))
        if code >= 400:
            raise HTTPException(status_code=code, detail=payload.get("error", "Request failed"))
        return JSONResponse(status_code=code, content=payload)

    @fast_app.post("/v1/feedback", tags=["Observability"])
    def feedback(req: FeedbackRequest, request: Request) -> JSONResponse:
        code, payload = service.dispatch_post("/v1/feedback", req.model_dump(), _client_ip(request))
        if code >= 400:
            raise HTTPException(status_code=code, detail=payload.get("error", "Request failed"))
        return JSONResponse(status_code=code, content=payload)

    @fast_app.get("/v1/admin/status", tags=["Admin & Governance"])
    def admin_status() -> Dict[str, Any]:
        status = service.store.get_admin_status()
        status["observability"] = METRICS.snapshot()
        return status

    @fast_app.get("/v1/admin/conflicts", tags=["Admin & Governance"])
    def admin_conflicts() -> Dict[str, Any]:
        return {"conflicts": service.store.get_conflicts()}

    @fast_app.post("/v1/admin/crawl", tags=["Admin & Governance"])
    def admin_crawl(req: CrawlRequest, request: Request) -> JSONResponse:
        code, payload = service.dispatch_post("/v1/admin/crawl", req.model_dump(), _client_ip(request))
        if code >= 400:
            raise HTTPException(status_code=code, detail=payload.get("error", "Crawl failed"))
        return JSONResponse(status_code=code, content=payload)

    @fast_app.post("/v1/admin/rollback", tags=["Admin & Governance"])
    def admin_rollback(req: RollbackRequest, request: Request) -> JSONResponse:
        code, payload = service.dispatch_post("/v1/admin/rollback", req.model_dump(), _client_ip(request))
        return JSONResponse(status_code=code, content=payload)

    @fast_app.post("/v1/admin/provider", tags=["Admin & Governance"])
    def admin_provider(req: ProviderRequest, request: Request) -> JSONResponse:
        code, payload = service.dispatch_post("/v1/admin/provider", req.model_dump(), _client_ip(request))
        if code >= 400:
            raise HTTPException(status_code=code, detail=payload.get("error", "Invalid provider"))
        return JSONResponse(status_code=code, content=payload)

    return fast_app


app = create_app()


if __name__ == "__main__":
    print(f"AU-Setu FastAPI server running on http://{settings.host}:{settings.port}")
    print(f"  Demo AU Bank Portal : http://{settings.host}:{settings.port}/")
    print(f"  Swagger API Docs    : http://{settings.host}:{settings.port}/docs")
    print(f"  Admin Console       : http://{settings.host}:{settings.port}/admin")
    print(f"  Widget Script       : http://{settings.host}:{settings.port}/widget/au-setu-widget.js")
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning")
