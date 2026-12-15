# Installation guide

## 1. Local development (SQLite, fastest)

Requirements: Python 3.12, Node.js 20+ (tested on Node 24, npm 11), Windows/macOS/Linux.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate                     # bash: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
python ../scripts/seed_demo.py             # optional demo data (dev only)
uvicorn app.main:app --reload --port 8000
```

```powershell
cd frontend
npm install
npm run dev                                # http://localhost:5173
```

Vite proxies `/api` to `http://127.0.0.1:8000`, so the refresh-token cookie stays same-origin.

## 2. Local development with PostgreSQL

Any PostgreSQL 14+ works. Set `DATABASE_URL` (in `.env` at the repo root or `backend/.env`):

```
DATABASE_URL=postgresql+psycopg://insightiq:password@localhost:5432/insightiq
```

then run `alembic upgrade head`.

**No PostgreSQL installed?** `pip install pgserver` gives an embedded PostgreSQL 16:

```powershell
cd backend
.venv\Scripts\python ../scripts/local_postgres.py           # prints DATABASE_URL, keeps running
.venv\Scripts\python ../scripts/local_postgres.py --check   # migrate + alembic check, then stop
.venv\Scripts\python ../scripts/test_postgres.py            # run the test suite on PostgreSQL
```

## 3. Docker Compose (production-like)

```bash
cp .env.example .env     # SECRET_KEY (python -c "import secrets; print(secrets.token_urlsafe(48))"), POSTGRES_PASSWORD
docker compose up -d --build
# → http://localhost:8080
```

Services:

| Service | Image | Notes |
|---|---|---|
| `postgres` | postgres:16-alpine | volume `pgdata` |
| `backend` | `docker/backend.Dockerfile` | runs `alembic upgrade head` then uvicorn with `--proxy-headers`. Not published, only reachable through nginx. Volume `storage` holds uploads, parquet versions and reports. |
| `frontend` | `docker/frontend.Dockerfile` | builds Vite, nginx serves the SPA and proxies `/api`. Sets security headers/CSP and a 60 MB body limit. |
| `ollama` | ollama/ollama | only with `--profile ai` |

Demo data inside Docker (development only):
`docker compose run --rm -e ENVIRONMENT=development backend python /scripts/seed_demo.py --small`

**TLS:** in `ENVIRONMENT=production` the refresh cookie is `Secure`. Browsers accept that on `http://localhost`, but any
other host needs HTTPS (put nginx/Traefik/Caddy with a certificate in front).

## 4. Local AI with Ollama (optional, free)

1. Install Ollama from https://ollama.com.
2. Run `ollama pull llama3.1:8b` (≈4.7 GB; any chat model works, e.g. `qwen2.5:7b` or `llama3.2:3b` for low-RAM machines).
3. Set `OLLAMA_MODEL` if you use a different model. InsightIQ probes `OLLAMA_URL` every 30 s. Settings → AI provider shows the status.

**Low-end machines (8 GB RAM, no GPU).** CPU-only generation is slow: `qwen2.5:3b` ran at about 3 tokens/s on the dev
laptop and timed out, while `qwen2.5:1.5b` ran at about 9 tokens/s and answered free-form questions in 20–30 s. Use these settings:

```
OLLAMA_MODEL=qwen2.5:1.5b
OLLAMA_NUM_CTX=4096
OLLAMA_KEEP_ALIVE=1m
AI_ROUTING=engine_first
```
`OLLAMA_KEEP_ALIVE=1m` unloads the model from RAM a minute after the last question, freeing about 1.5 GB for other apps.

With `engine_first`, the questions the deterministic engine understands are answered instantly and exactly by it,
and only the rest go to the LLM. Small models make more mistakes (for example, picking a similar column), so always
check the SQL shown with each answer. Figures in the narrative that don't match the query result are replaced automatically.

`AI_PROVIDER=none` disables the LLM entirely. The deterministic analytics engine still answers the supported
question types (totals, growth, top products/customers, regions, profit drivers, expense breakdown and growth,
anomalies, forecasts, breakdowns "by <column>").

## 5. Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | development | `production` enforces `SECRET_KEY`, disables reset-token exposure and sets the cookie as `Secure` |
| `SECRET_KEY` | dev placeholder | JWT signing key (**required** in production) |
| `DATABASE_URL` | SQLite `storage/insightiq.db` | SQLAlchemy URL |
| `STORAGE_DIR` | `storage/` | uploads, versions (parquet), reports |
| `MAX_UPLOAD_MB` | 50 | upload limit |
| `CORS_ORIGINS` | localhost:5173, :8080 | JSON list |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | 15 / 7 | token lifetimes |
| `EXPOSE_RESET_TOKEN` | true (forced false in prod) | development only: shows the reset link in the app when no `SMTP_HOST` is set |
| `SMTP_HOST` / `SMTP_PORT` | empty / 587 | mail server for password-reset emails (empty = don't send) |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | empty | SMTP login (optional) |
| `SMTP_FROM` / `SMTP_SECURITY` | `InsightIQ <no-reply@localhost>` / starttls | sender address; `starttls`, `ssl` or `none` |
| `FRONTEND_URL` | http://localhost:5173 | public web address used in email links |
| `REDIS_URL` | empty | e.g. `redis://redis:6379/0`: share rate limits and KPI cache across workers (Compose sets it) |
| `JOB_SWEEPER_ENABLED` / `JOB_STALE_MINUTES` | true / 10 | resume imports interrupted by a restart; a running import older than this counts as interrupted |
| `AI_PROVIDER` | ollama | `ollama` or `none` |
| `OLLAMA_URL` / `OLLAMA_MODEL` | localhost:11434 / llama3.1:8b | LLM endpoint |
| `OLLAMA_NUM_CTX` | 8192 | model context window (4096 on low-RAM machines) |
| `OLLAMA_KEEP_ALIVE` | 5m | how long Ollama keeps the model loaded after a request |
| `AI_ROUTING` | llm_first | `llm_first` or `engine_first` (built-in engine first, LLM for the rest) |
| `QUERY_TIMEOUT_SECONDS` / `QUERY_ROW_LIMIT` | 10 / 1000 | AI SQL sandbox limits |
| `RATE_LIMIT_*` | auth 20, ai 30, default 300 per minute per IP | sliding window (Redis when `REDIS_URL` is set, else in-memory) |
| `DEMO_EMAIL` / `DEMO_PASSWORD` | demo@insightiq.dev / DemoPass123! | used only by `seed_demo.py` |

## 6. Regenerating sample data

```powershell
cd backend
.venv\Scripts\python ../scripts/generate_sample_data.py     # deterministic (seed 42)
```
