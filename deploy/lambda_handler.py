"""AWS Lambda HTTP API Gateway handler wrapping AUSetuAppService (no EC2/VPC needed)."""

import json
import os
from typing import Any, Dict

from backend.app import AUSetuAppService, ROOT_DIR

_SERVICE: AUSetuAppService | None = None


def _get_service() -> AUSetuAppService:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = AUSetuAppService(db_path=os.getenv("DB_PATH", "/tmp/au_setu.db"))
    return _SERVICE


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    svc = _get_service()
    http = (event.get("requestContext") or {}).get("http") or {}
    method = (http.get("method") or event.get("httpMethod") or "GET").upper()
    path = http.get("path") or event.get("rawPath") or "/"
    client_ip = http.get("sourceIp") or "127.0.0.1"

    headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Content-Type",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    }

    if method == "OPTIONS":
        return {"statusCode": 200, "headers": {**headers, "Content-Type": "application/json"}, "body": '{"ok":true}'}

    if method == "GET":
        code, kind, payload = svc.dispatch_get(path)
        if kind == "file":
            rel_path, ctype = payload
            full = os.path.join(ROOT_DIR, rel_path)
            if not os.path.isfile(full):
                return {"statusCode": 404, "headers": headers, "body": '{"error":"File not found"}'}
            with open(full, "r", encoding="utf-8") as f:
                return {"statusCode": 200, "headers": {**headers, "Content-Type": ctype}, "body": f.read()}
        return {
            "statusCode": code,
            "headers": {**headers, "Content-Type": "application/json; charset=utf-8"},
            "body": json.dumps(payload, ensure_ascii=False),
        }

    if method == "POST":
        raw_body = event.get("body") or "{}"
        try:
            body = json.loads(raw_body) if isinstance(raw_body, str) else raw_body
        except Exception:
            return {"statusCode": 400, "headers": headers, "body": '{"error":"Invalid JSON body"}'}
        if path == "/v1/chat/stream":
            # HTTP API Lambda buffered JSON fallback
            path = "/v1/chat"
        code, payload = svc.dispatch_post(path, body, client_ip)
        return {
            "statusCode": code,
            "headers": {**headers, "Content-Type": "application/json; charset=utf-8"},
            "body": json.dumps(payload, ensure_ascii=False),
        }

    return {"statusCode": 405, "headers": headers, "body": '{"error":"Method not allowed"}'}
