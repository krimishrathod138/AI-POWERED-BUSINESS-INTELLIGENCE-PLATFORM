# InsightIQ as one container for Hugging Face Spaces (Docker SDK).
# The API serves the built frontend itself; SQLite and uploads live on the container disk,
# which is wiped whenever the Space restarts or rebuilds (free tier = demo only).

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

# Spaces run the container as uid 1000
RUN useradd --create-home --uid 1000 user
WORKDIR /home/user/app

COPY --chown=user backend/requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=user backend/ ./
COPY --chown=user data/sample/ /home/user/data/sample/
COPY --chown=user --from=web /web/dist /home/user/web
COPY --chown=user deploy/huggingface/start.sh /home/user/start.sh

USER user
ENV ENVIRONMENT=production \
    STORAGE_DIR=/home/user/storage \
    DATABASE_URL=sqlite:////home/user/storage/insightiq.db \
    STATIC_DIR=/home/user/web \
    AI_PROVIDER=none \
    FRAME_ANCESTORS="https://huggingface.co" \
    REFRESH_COOKIE_SAMESITE=none \
    CORS_ORIGINS='[]' \
    PORT=7860

EXPOSE 7860
CMD ["sh", "/home/user/start.sh"]
