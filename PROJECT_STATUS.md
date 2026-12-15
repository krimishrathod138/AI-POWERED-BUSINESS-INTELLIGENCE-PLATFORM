# PROJECT STATUS

## Environment findings (2026-12-14)
- Python 3.12.10, Node 24.20, npm 11.19, Git available.
- Docker and PostgreSQL are NOT installed on the dev machine. Ollama 0.40 with `qwen2.5:1.5b` was installed
  on 2026-12-14 (8 GB RAM, CPU only; `AI_ROUTING=engine_first` in `backend/.env`).
  - SQLite for quick local runs. **Embedded PostgreSQL 16 via `pgserver`** is used to verify migrations and to run the full test suite.
  - The AI uses the deterministic fallback engine when Ollama is absent. The LLM path is tested with a fake provider.

## Phases
- [x] Phase 1: architecture, scaffolding, 20-table model, Alembic migration, auth (Argon2, JWT, refresh rotation + reuse detection, reset)
- [x] Phase 2: workspaces/RBAC/tenant isolation, staged upload, profiling, cleaning engine with versions/revert
- [x] Phase 3: DuckDB analytics engine, KPIs (gross/net profit, growth, RFM, CLV), dashboards API
- [x] Phase 4: AI: SQL guard, sandbox, Ollama provider, grounding check, deterministic fallback, insights engine
- [x] Phase 5: anomaly detection, forecasting with holdout model selection, executive summary
- [x] Phase 6: reports, React frontend (all 21+ pages), demo seed, Playwright E2E, Docker/Compose/Nginx files, docs

## Tests (final run 2026-12-15)
- Backend: 115 passed on SQLite, 115 on PostgreSQL 16, 115 with the Redis-backed limiter/cache (fakeredis)
- Frontend: lint 0 errors; 24 Vitest tests passed; `npm run build` clean
- E2E: full workflow passed in Chromium, Firefox and WebKit; axe accessibility audit (every page, light + dark) passed
- Full-app audit (`frontend/e2e/audit.mjs`): no app errors on any page; every chart type checked visually

## Production readiness (2026-12-15)
- Password-reset emails over SMTP (`SMTP_*`), sent after the response; tokens never logged.
- Interrupted imports are resumed after a restart (job sweeper + atomic job claim).
- Optional Redis (`REDIS_URL`) shares rate limits and the KPI cache across workers; Compose now includes Redis.
- Accessibility fixes from the axe audit (contrast, label-in-name, keyboard-reachable tables and sorting).
- Modular ECharts: chart bundle 1,128 kB → 620 kB.
- GitHub Actions CI: backend (SQLite; PostgreSQL + Redis), frontend, Docker stack build + smoke test, E2E × 3 browsers.
- Git repository initialised with the first commit (no remote; nothing pushed).

## Expense / purchase-register support (2026-12-14)
- Home dashboard, insights, executive summary and reports now work for workspaces that only have spend data
  (spend KPIs, categories, vendors, concentration, largest transactions, spend forecast).
- Serial-number columns are identifiers, not measures; pickers default to the real amount column.

## Not verified
- Docker images: only the CI `docker` job builds and runs them, and CI hasn't run yet (no GitHub remote).
- Live Ollama answer quality beyond hand checks with `qwen2.5:1.5b`; real screen readers; a real SMTP provider.

## Possible next steps
- Push to GitHub so CI runs (first run of the Docker and cross-browser jobs).
- Replace the 48 `no-explicit-any` lint warnings with real types.
- A separate worker process (RQ/Celery) if imports ever need to scale beyond the web process.
