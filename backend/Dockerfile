# Production FastAPI + OR-Tools + PostgreSQL + Alembic container for AWS ECS Fargate (ARM64)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SHAADISETU_ENVIRONMENT=prod \
    SHAADISETU_STORAGE_BACKEND=postgres \
    SHAADISETU_AUTO_MIGRATE=true \
    SHAADISETU_AUTH_ENABLED=true \
    SHAADISETU_SESSION_COOKIE_SECURE=true \
    PYTHONPATH=/app

WORKDIR /app

# Install runtime shared libs needed by psycopg/libstdc++ (OR-Tools) and curl for container healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    libstdc++6 \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-postgres.txt ./
RUN pip install --upgrade pip && \
    pip install -r requirements.txt -r requirements-postgres.txt

COPY alembic.ini ./alembic.ini
COPY alembic ./alembic
COPY app ./app

RUN useradd --create-home --shell /usr/sbin/nologin shaadisetu && \
    chown -R shaadisetu:shaadisetu /app

USER shaadisetu

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/v1/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
