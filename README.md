# InsightIQ – AI Business Intelligence & Predictive Analytics Platform

InsightIQ turns raw business spreadsheets (sales, expenses, customers, products) into dashboards, KPIs, automated
insights, anomaly reports, forecasts and executive reports, with an AI data analyst that answers questions in plain
English **without ever inventing numbers**.

Everything runs on free and open-source software. No paid API keys are needed. The optional LLM runs locally with Ollama.

![Business dashboard](docs/screenshots/dashboard-light.png)

| | |
|---|---|
| ![Dashboard builder](docs/screenshots/dashboard-view-light.png) | ![Forecasting](docs/screenshots/forecasting-light.png) |
| ![Anomaly detection](docs/screenshots/anomalies-light.png) | ![Analytics explorer, dark theme](docs/screenshots/explorer-dark.png) |

## Features

| Area | What it does |
|---|---|
| **Auth & tenancy** | Argon2 passwords, 15-min JWT access tokens, rotating refresh tokens in an httpOnly cookie with reuse detection, password reset. Workspaces with roles (Super Admin, Workspace Admin, Analyst, Viewer) are enforced on the backend. Non-members get 404s. |
| **Data ingestion** | CSV/XLSX/XLS drag-and-drop with progress bar, 50 MB limit, file-signature validation, worksheet selection, preview before import, duplicate-file detection. The original file is stored byte-for-byte and never overwritten. |
| **Profiling** | Column types, missing values, distributions, outliers, duplicates, a quality score and business-role detection (revenue, cost, date, region…). |
| **Cleaning** | 11 operations, each previewed before/after. Every change creates a new version with a history log and one-click revert. Outliers are flagged by default, never silently removed. |
| **Analytics** | DuckDB aggregation engine. KPIs include gross vs net profit, margins, AOV, MoM/YoY growth, RFM and CLV. Division is safe, partial months are excluded, and metric mapping can be set manually. |
| **Dashboard builder** | 10 chart types, measures/aggregations, filters, date ranges, sort, drill-down hierarchies, global filters, CSV/PNG export, JSON import/export. Configurations are stored in PostgreSQL. |
| **AI data analyst** | NL→SQL through a local LLM. The SQL is validated with sqlglot (SELECT-only, table allow-list, LIMIT) and runs in a sandboxed in-memory DuckDB with a timeout. Numbers in the narrative are grounded against the results. A deterministic engine handles questions when no LLM is available, and every answer labels which engine produced it. |
| **Insights** | Statistical trend, margin, concentration, regional and expense-growth insights, each with evidence and a suggested investigation. Spike-inflated comparisons are called out rather than reported as collapses. |
| **Anomaly detection** | Isolation Forest with robust-z explanations, plus time-series anomalies against a rolling-median baseline. Results are always framed as "review", never "fraud". |
| **Forecasting** | Moving average, linear+seasonal, Holt-Winters and ARIMA are compared on a chronological holdout (MAE/RMSE/MAPE). The best model gives approximate intervals. The app refuses when history is insufficient, and every forecast is labelled as an estimate. |
| **Reports** | PDF (with charts), Excel and CSV executive reports with selectable sections, plus an export history. |
| **UX** | Light and dark themes, a collapsible sidebar, responsive layouts from desktop to phone, an accessible colour palette (CVD-validated, never colour-only deltas) and table views for every chart. |

## Quick start (local, no Docker)

Prerequisites: **Python 3.12**, **Node 20+** (tested with Node 24).

```powershell
# 1) Backend
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head              # creates storage/insightiq.db (SQLite) – or set DATABASE_URL for PostgreSQL
python ../scripts/seed_demo.py    # optional: demo account + synthetic datasets + a dashboard (~30 s; --small for 3k rows)
uvicorn app.main:app --port 8000  # API docs: http://localhost:8000/api/docs

# 2) Frontend (new terminal)
cd frontend
npm install
npm run dev                       # http://localhost:5173  (proxies /api to :8000)
```

Sign in with the **development-only** demo account `demo@insightiq.dev` / `DemoPass123!`, created by `seed_demo.py`.
The first account ever registered becomes the Super Admin.

**Optional local AI:** install [Ollama](https://ollama.com) and run `ollama pull llama3.1:8b`. InsightIQ detects it
automatically. Without it the AI analyst uses the deterministic engine and says so on every answer.

## Quick start (Docker)

```bash
cp .env.example .env          # set SECRET_KEY and POSTGRES_PASSWORD
docker compose up -d --build  # postgres + redis + api + nginx/web → http://localhost:8080
docker compose run --rm -e ENVIRONMENT=development backend python /scripts/seed_demo.py --small   # optional demo data
docker compose --profile ai up -d && docker compose exec ollama ollama pull llama3.1:8b         # optional local LLM
```

> Docker isn't installed on the development machine. The CI workflow builds the images, starts the whole stack and
> smoke-tests it through nginx on every push. See [docs/TESTING.md](docs/TESTING.md).

Set `SMTP_HOST` (and friends, see `.env.example`) so password-reset emails can be sent in production.

## Free demo hosting (Render)

[deploy/container/](deploy/container/) packages the app as one container: the API serves the built frontend,
SQLite and uploads live on the instance's temporary disk, and the deterministic engine answers questions.
[render.yaml](render.yaml) describes it as one free Render web service.

1. Push this repository to GitHub.
2. On [render.com](https://render.com), sign in with GitHub → **New → Blueprint** → pick the repository → **Apply**.

Free instances have 512 MB RAM, sleep after 15 minutes without traffic (the next visit takes about a minute)
and lose their data on every restart or redeploy, so this is a demo, not a place for real business data.

The same container also runs on Hugging Face Spaces (`python scripts/deploy_huggingface.py <user>/insightiq`),
but Docker Spaces there need a PRO subscription.

## Tests

```powershell
cd backend;  .venv\Scripts\python -m pytest              # 115 tests (SQLite)
cd backend;  .venv\Scripts\python ../scripts/test_postgres.py   # same suite on embedded PostgreSQL 16
cd frontend; npm test                                    # 24 Vitest unit/component tests
cd frontend; npm run test:e2e                            # Playwright: workflow in Chromium, Firefox, WebKit + accessibility audit
```

CI (`.github/workflows/ci.yml`) runs the backend on SQLite and on PostgreSQL + Redis, lint/types/unit/build, the
Docker stack smoke test and the E2E suite in all three browsers.

Results, coverage of the E2E workflow and known limitations: **[docs/TESTING.md](docs/TESTING.md)**.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): diagram, key decisions, AI request flow, data model
- [Installation guide](docs/INSTALL.md): local, PostgreSQL, Docker, Ollama, configuration reference
- [User guide](docs/USER_GUIDE.md): walkthrough of every page and a 5-minute demo script
- [API reference](docs/API.md): endpoint overview (interactive Swagger UI at `/api/docs`)
- [Testing & limitations](docs/TESTING.md)
- [Portfolio description](docs/PORTFOLIO.md)

## Tech stack

React 19 · TypeScript · Vite · Tailwind CSS · Apache ECharts · TanStack Query · React Router · Axios · Lucide —
FastAPI · Pydantic · SQLAlchemy 2 · Alembic · PostgreSQL / SQLite · DuckDB · Pandas · scikit-learn · statsmodels ·
sqlglot · ReportLab · openpyxl — Ollama (optional) — Pytest · Vitest · Playwright — Docker · Nginx.

## Sample data

`data/sample/` holds **synthetic** data generated by `scripts/generate_sample_data.py` (seed 42): 50,000 sales
orders for 2024–2026, plus customers, products, expenses, regional performance and a deliberately messy
data-quality test set. It contains planted storylines (a declining region, rising discounting, marketing cost
surge, injected anomalies) so the insights, anomaly and forecasting features have something real to find.
It is not real business data.
