"""Environment-driven configuration for AU-Setu (with automatic .env file loading)."""

import os
from dataclasses import dataclass


def _load_dotenv_if_present() -> None:
    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ and v:
                    os.environ[k] = v
    except Exception:
        pass


_load_dotenv_if_present()


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    host: str = os.getenv("AU_SETU_HOST", "0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    port: int = int(os.getenv("AU_SETU_PORT") or os.getenv("PORT") or "8000")
    db_path: str = os.getenv(
        "DB_PATH",
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "au_setu.db"),
    )
    database_url: str = os.getenv("DATABASE_URL", "")
    redis_url: str = os.getenv("REDIS_URL", "")
    user_agent: str = os.getenv(
        "AU_SETU_USER_AGENT",
        "AU-Setu-HackathonBot/1.0 (+https://www.au.bank.in; authorized-easm-rag)",
    )
    llm_provider: str = os.getenv("LLM_PROVIDER", "offline")  # offline | gemini | groq | bedrock | openai
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    groq_whisper_model: str = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    aws_region: str = os.getenv("AWS_REGION", "ap-south-1")
    bedrock_model_id: str = os.getenv(
        "BEDROCK_MODEL_ID", "anthropic.claude-3-5-sonnet-20241022-v2:0"
    )
    cache_ttl_seconds: int = int(os.getenv("CACHE_TTL_SECONDS", "86400"))
    semantic_cache_threshold: float = float(os.getenv("SEMANTIC_CACHE_THRESHOLD", "0.94"))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "240"))
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "3.5"))
    enable_scheduler: bool = os.getenv("ENABLE_SCHEDULER", "false").lower() == "true"
    crawl_refresh_hours: int = int(os.getenv("CRAWL_REFRESH_HOURS", "24"))


settings = Settings()
