"""Zero-dependency HTTP API Server & Static Host for AU-Setu Widget and Admin Console."""

import json
import os
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Deque, Dict, Optional, Tuple
from urllib.parse import urlparse

from backend.config import settings
from backend.engine.llm_adapter import transcribe_audio_base64
from backend.engine.pipeline import AUAssistantPipeline
from backend.ingestion.crawler import CompliantSitemapCrawler
from backend.retrieval.hybrid_store import HybridKnowledgeStore

ROOT_DIR = os.path.dirname(os.path.dirname(__file__))


def build_openapi_spec() -> Dict[str, Any]:
    """Return OpenAPI 3.0.3 contract for versioned AU-Setu REST APIs."""
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "AU-Setu Conversational Discovery API",
            "version": "1.1.0",
            "description": "Citation-grounded, multilingual, PII-safe RAG search API for AU Small Finance Bank.",
        },
        "paths": {
            "/v1/health": {"get": {"summary": "Health and active config version"}},
            "/v1/chat": {
                "post": {
                    "summary": "Natural-language banking Q&A with sentence citations",
                    "requestBody": {"required": True},
                }
            },
            "/v1/chat/stream": {
                "post": {
                    "summary": "Real-time Server-Sent Events (SSE) streaming conversational search",
                    "requestBody": {"required": True},
                }
            },
            "/v1/voice": {"post": {"summary": "Multilingual / Hinglish voice transcript or audio ASR Q&A"}},
            "/v1/feedback": {"post": {"summary": "Record thumbs-up/down quality & grounding feedback per audit_id"}},
            "/v1/admin/status": {"get": {"summary": "Crawl telemetry, quarantine list, conflicts, and cost metrics"}},
            "/v1/admin/conflicts": {"get": {"summary": "Active vs. quarantined /old/ policy conflict pairs"}},
            "/v1/admin/crawl": {"post": {"summary": "Trigger seed, live sitemap discovery+fetch, or custom URL ingestion"}},
            "/v1/admin/rollback": {"post": {"summary": "1-click rollback to prior index and prompt version"}},
        },
    }


class RateLimiter:
    def __init__(self, max_per_min: int = 60) -> None:
        self.max_per_min = max_per_min
        self.hits: Dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, ip: str) -> bool:
        now = time.time()
        q = self.hits[ip]
        while q and now - q[0] > 60.0:
            q.popleft()
        if len(q) >= self.max_per_min:
            return False
        q.append(now)
        return True


class AUSetuAppService:
    """Transport-agnostic JSON/static service handler (testable without socket bind)."""

    def __init__(self, db_path: str = settings.db_path) -> None:
        self.store = HybridKnowledgeStore(db_path)
        self.pipeline = AUAssistantPipeline(self.store)
        self.crawler = CompliantSitemapCrawler()
        self.limiter = RateLimiter(settings.rate_limit_per_minute)
        self._scheduler_timer: Optional[threading.Timer] = None
        if settings.enable_scheduler:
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

        seed_res = self.store.ingest_seed_corpus()
        if mode == "live_sitemap":
            base_url = str(body.get("base_url", "https://www.au.bank.in"))
            max_urls = int(body.get("max_urls", 25))
            live = self.crawler.discover_sitemap_urls(base_url=base_url, max_urls=max_urls)
            seed_res["live_sitemap_probe"] = live
            if body.get("fetch", False) and live.get("urls"):
                fetched = self.crawler.fetch_and_parse_urls(
                    live["urls"],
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

    def dispatch_get(self, path: str) -> Tuple[int, str, Any]:
        """Returns (status_code, kind ['json'|'file'], payload_or_relpath)."""
        if path == "/v1/health":
            return 200, "json", {
                "status": "ok",
                "env": settings.app_env,
                "llm_provider": os.getenv("LLM_PROVIDER", settings.llm_provider),
                "has_gemini_key": bool(os.getenv("GEMINI_API_KEY", settings.gemini_api_key)),
                "has_groq_key": bool(os.getenv("GROQ_API_KEY", settings.groq_api_key)),
                "config": self.store.get_active_config(),
            }
        if path == "/v1/openapi.json":
            return 200, "json", build_openapi_spec()
        if path == "/v1/admin/status":
            return 200, "json", self.store.get_admin_status()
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
            with self.store._lock:
                self.store.conn.execute("DELETE FROM response_cache")
                self.store.conn.commit()
            return 200, {"llm_provider": provider, "key_configured": bool(api_key or provider == "offline")}

        return 404, {"error": f"Unknown endpoint: {path}"}

    def stream_chat_events(self, body: Dict[str, Any], client_ip: str = "127.0.0.1"):
        """Yield SSE (event_name, dict_or_str) tuples for real-time streaming UI."""
        if not self.limiter.allow(client_ip):
            yield "error", {"error": "Rate limit exceeded. Please try again shortly."}
            return
        q = str(body.get("query", "")).strip()
        if not q:
            yield "error", {"error": "query is required"}
            return

        yield "status", {"step": "normalizing", "label": "Checking guardrails & normalizing Hinglish/English query..."}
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


def create_server(host: str = settings.host, port: int = settings.port, db_path: str = settings.db_path) -> ThreadingHTTPServer:
    service = AUSetuAppService(db_path=db_path)

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, rel_path: str, content_type: str) -> None:
            full = os.path.join(ROOT_DIR, rel_path)
            if not os.path.isfile(full):
                self._send_json(404, {"error": "File not found"})
                return
            with open(full, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_OPTIONS(self) -> None:
            self._send_json(200, {"ok": True})

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            code, kind, payload = service.dispatch_get(path)
            if kind == "file":
                self._send_file(payload[0], payload[1])
            else:
                self._send_json(code, payload)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                body = self._read_json()
            except Exception:
                self._send_json(400, {"error": "Invalid JSON body"})
                return

            if path == "/v1/chat/stream":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()
                for ev_name, ev_data in service.stream_chat_events(body, self.client_address[0]):
                    frame = f"event: {ev_name}\ndata: {json.dumps(ev_data, ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(frame)
                    self.wfile.flush()
                    if ev_name == "token":
                        time.sleep(0.015)
                return

            code, payload = service.dispatch_post(path, body, self.client_address[0])
            self._send_json(code, payload)

        def log_message(self, format: str, *args: Any) -> None:
            return  # Keep server output clean

    srv = ThreadingHTTPServer((host, port), Handler)
    srv.au_service = service  # type: ignore[attr-defined]
    return srv


if __name__ == "__main__":
    srv = create_server()
    print(f"AU-Setu server running on http://{settings.host}:{settings.port}")
    print(f"  Demo AU Bank Portal : http://{settings.host}:{settings.port}/")
    print(f"  Admin Console       : http://{settings.host}:{settings.port}/admin")
    print(f"  Widget Script       : http://{settings.host}:{settings.port}/widget/au-setu-widget.js")
    print(f"  OpenAPI Schema      : http://{settings.host}:{settings.port}/v1/openapi.json")
    srv.serve_forever()
