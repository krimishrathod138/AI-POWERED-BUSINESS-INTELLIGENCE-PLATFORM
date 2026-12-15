#!/bin/sh
set -e
# Use the SECRET_KEY Space secret if one is set; otherwise make a random key for this run.
# (Storage is wiped on restart anyway, so a new key only means everyone signs in again.)
if [ -z "$SECRET_KEY" ]; then
  SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  export SECRET_KEY
fi
mkdir -p "$STORAGE_DIR"
python -m alembic upgrade head
# One worker: rate limits and caches are in memory (no Redis on the free tier).
# The Space proxy is the only way in, so its X-Forwarded-For is trusted for per-client rate limits.
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}" --workers 1 \
  --proxy-headers --forwarded-allow-ips='*'
