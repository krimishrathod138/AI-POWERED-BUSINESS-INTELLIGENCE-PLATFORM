# InsightIQ API – FastAPI on Python 3.12
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# libgomp is needed by scikit-learn / numpy wheels
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ /app/
COPY scripts/ /scripts/
COPY data/sample/ /data/sample/

# Non-root user; storage volume is owned by it
RUN useradd --create-home --uid 10001 insightiq \
    && mkdir -p /storage && chown -R insightiq:insightiq /storage /app
USER insightiq

ENV STORAGE_DIR=/storage
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -fsS http://localhost:8000/api/health || exit 1

# Apply migrations, then serve. --proxy-headers: trust X-Forwarded-For from the nginx container only
# (the API port is not published outside the compose network).
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-2} --proxy-headers --forwarded-allow-ips='*'"]
