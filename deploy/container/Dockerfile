# InsightIQ as one container for free/simple hosts (Render, Hugging Face Spaces, any Docker host).
# The API serves the built frontend itself; SQLite and uploads live on the container disk,
# which free hosts wipe on every restart or redeploy (demo use only).

FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npx tsc -b && npx vite build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Non-root user (uid 1000 is also what Hugging Face Spaces expects)
RUN useradd --create-home --uid 1000 user
WORKDIR /home/user/app

COPY --chown=user backend/requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=user backend/ ./
COPY --chown=user data/sample/ /home/user/data/sample/
COPY --chown=user --from=web /web/dist /home/user/web
COPY --chown=user deploy/container/start.sh /home/user/start.sh

USER user
# Hosts may override any of these (e.g. PORT, which Render and Spaces set themselves).
ENV ENVIRONMENT=production \
    STORAGE_DIR=/home/user/storage \
    DATABASE_URL=sqlite:////home/user/storage/insightiq.db \
    STATIC_DIR=/home/user/web \
    AI_PROVIDER=none \
    CORS_ORIGINS='[]' \
    PORT=8000

EXPOSE 8000
CMD ["sh", "/home/user/start.sh"]
