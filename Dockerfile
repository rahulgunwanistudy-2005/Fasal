FROM python:3.12.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FASAL_ENV=demo \
    FASAL_DB_PATH=/data/fasal.db \
    FASAL_ALLOWED_ORIGINS=http://localhost:8000 \
    FASAL_RATE_LIMIT_PER_MINUTE=120 \
    FASAL_LOG_LEVEL=INFO

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home --uid 10001 fasal \
    && mkdir -p /data \
    && chown -R fasal:fasal /app /data
USER fasal
EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3)" || exit 1
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
