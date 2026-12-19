FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AU_SETU_HOST=0.0.0.0 \
    AU_SETU_PORT=8000 \
    APP_ENV=production \
    ENABLE_SCHEDULER=true \
    CRAWL_REFRESH_HOURS=24

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libmupdf-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir "psycopg[binary]>=3.2.0" "redis>=5.0.0"

COPY backend ./backend
COPY widget ./widget
COPY demo ./demo
COPY eval ./eval

RUN mkdir -p /app/data && useradd -m -u 1000 ausetu && chown -R ausetu:ausetu /app
USER ausetu

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/v1/health || exit 1

CMD ["sh", "-c", "uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
