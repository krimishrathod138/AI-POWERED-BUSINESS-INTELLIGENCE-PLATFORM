# InsightIQ – Architecture

## System overview

```
┌──────────────────────────┐      HTTPS / JSON (JWT bearer)      ┌──────────────────────────────────────┐
│  React + TS + Vite SPA   │ ──────────────────────────────────▶ │  FastAPI  (/api/v1)                  │
│  Tailwind · ECharts      │                                      │  ├─ api/        routers (thin)        │
│  TanStack Query · Axios  │ ◀────────────────────────────────── │  ├─ services/   business logic        │
└──────────────────────────┘                                      │  ├─ repositories/ data access         │
             ▲                                                     │  ├─ analytics/  KPI + DuckDB engine   │
             │ static build served by Nginx (docker)               │  ├─ ai/         NL→SQL, guard, fallback│
                                                                   │  ├─ ml/         anomalies, forecasts  │
                                                                   │  └─ workers/    background jobs       │
                                                                   └──────┬──────────────┬─────────────────┘
                                                                          │              │
                                              metadata (SQLAlchemy/Alembic)│              │ analytical reads
                                                                          ▼              ▼
                                                             ┌────────────────┐   ┌─────────────────────────┐
                                                             │  PostgreSQL     │   │ DuckDB (in-process)     │
                                                             │  users, ws,     │   │ over Parquet versions   │
                                                             │  datasets, ...  │   │ in storage/             │
                                                             └────────────────┘   └─────────────────────────┘
                                                                                          ▲
                                                                   ┌──────────────────────┴───────────┐
                                                                   │ storage/workspaces/<ws>/datasets/ │
                                                                   │   <ds>/original/<file>  (immutable)│
                                                                   │   <ds>/versions/v<n>.parquet       │
                                                                   └───────────────────────────────────┘
                                                     Optional:  Ollama (local LLM, http://localhost:11434)
```

## Key decisions

| Area | Decision | Reason |
|---|---|---|
| Metadata DB | PostgreSQL (docker-compose). SQLite fallback via `DATABASE_URL` for zero-install local dev & tests. | Postgres/Docker may be unavailable on a dev machine; models use portable types only. |
| Analytical storage | Every dataset version is persisted as Parquet; DuckDB queries it. | Columnar, fast, immutable versions, keeps large data out of Postgres. |
| Original files | Stored byte-for-byte under `original/`, never modified. | Requirement: never silently overwrite original data. |
| Cleaning | Each cleaning operation creates a **new** version (v1 = raw import). Revert = make an earlier version current. | Full history, auditability. |
| IDs | UUID4 strings. | Non-guessable across tenants; portable. |
| Auth | Argon2 hashing, short-lived JWT access tokens, opaque refresh tokens stored hashed with rotation + reuse detection (family revocation), delivered to browsers only as an httpOnly SameSite=Strict cookie (body delivery is opt-in for API clients via `X-Token-Delivery: body`). | Industry practice. |
| RBAC | Global role (`super_admin` / `user`) + workspace role (`workspace_admin`, `analyst`, `viewer`). Every workspace-scoped route resolves membership server-side. | Tenant isolation. |
| AI | Provider interface: `ollama` or `none`. Pipeline: plan → SQL → **sqlglot validation** → sandboxed DuckDB → explanation. Deterministic intent engine answers common questions when the LLM is unavailable or fails. | No paid keys; never fabricate numbers. |
| SQL sandbox | Fresh in-memory DuckDB per query, only allowlisted dataset tables loaded, `enable_external_access=false`, `lock_configuration=true`, SELECT-only AST check, row limit wrap, timeout via `interrupt()`. | Defense in depth. |
| ML | IsolationForest + robust z-score; forecasts: moving average, linear trend, Holt-Winters exponential smoothing, ARIMA; chronological holdout with MAE/RMSE/MAPE; best model chosen by holdout RMSE. | Requirement + honesty about data sufficiency. |
| Reports | ReportLab (PDF), OpenPyXL (Excel), CSV. | Free/open source. |
| Background jobs | `analytics_jobs` table + in-process background task; profiling after upload runs as a job. Jobs are claimed atomically (`queued → running`), and a recovery sweeper (startup + every minute) re-runs interrupted imports from the stored original. | Survives restarts without a broker; can be swapped for Celery/RQ. |
| Rate limiting & KPI cache | Sliding-window middleware (per IP + route group) and an LRU KPI cache keyed by dataset version. Both use Redis when `REDIS_URL` is set (sorted sets / JSON values, never pickle) and fall back to in-process if Redis is unreachable. | Works with one process and no extra services; consistent across workers with Redis. |
| Email | Standard-library SMTP (`app/core/mailer.py`), sent after the response; reset links and tokens never logged. | No vendor SDK; works with any SMTP provider. |

## Request flow: AI question

1. `POST /api/v1/workspaces/{ws}/ai/conversations/{id}/messages` with question + selected dataset ids.
2. Membership check → datasets filtered to the workspace.
3. Schema context built (table name, column names, types, detected business roles, sample values). **No credentials or env values ever reach the prompt.**
4. If Ollama is available: LLM returns JSON `{plan, sql}` → `sql_guard.validate()` → sandbox execute → LLM explains using only the returned rows → answer shows SQL + result table + chart.
5. Otherwise (or on any failure) the deterministic engine classifies intent (top products, growth, expenses, forecast, etc.), computes via the analytics engine, and explains with templates. The response's `engine` field states which path was used.

## Data model

See `backend/app/models/` – tables: users, refresh_tokens, password_resets, workspaces, workspace_members, datasets, dataset_versions, dataset_columns, data_profiles, cleaning_operations, dashboards, dashboard_widgets, saved_queries, ai_conversations, ai_messages, analytics_jobs, anomaly_results, forecast_models, generated_reports, audit_logs.
