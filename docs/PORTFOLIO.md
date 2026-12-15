# InsightIQ – portfolio description

**One-liner:** a full-stack, multi-tenant business intelligence platform that turns spreadsheets into dashboards,
statistical insights, anomaly reports and forecasts, with an AI analyst whose numbers are always computed, never generated.

## The problem
Small and mid-size businesses keep their numbers in Excel exports. Commercial BI tools are expensive and slow to set
up, and generic chatbots will confidently invent figures. InsightIQ is designed so that every number shown to the user
comes from a validated computation, and the AI is used only to plan queries and phrase results.

## What I built
- **21-page React + TypeScript app** (Vite, Tailwind, ECharts, TanStack Query) in light and dark themes, from
  desktop down to phone. It has a dashboard builder with 10 chart types, drill-down and global filters, plus an
  analytics explorer, a data-cleaning studio with versioning, and an AI chat with transparent SQL.
- **FastAPI backend** with a layered design (routes → services → repositories), 20-table SQLAlchemy model, Alembic
  migrations, JWT plus rotating refresh tokens with reuse detection, Argon2, role-based access, workspace isolation
  enforced server-side, audit log and rate limiting.
- **Analytics engine:** DuckDB aggregations with validated identifiers and bound parameters; business KPIs (gross vs
  net profit, margins, growth with partial-month handling, RFM, CLV); profiling and a quality score; 11 cleaning
  operations with preview and revert.
- **Safe NL→SQL:** a local LLM (Ollama) proposes SQL, which goes through sqlglot AST validation (SELECT-only,
  allow-listed tables, banned functions, LIMIT) and runs in a fresh DuckDB sandbox with no file or network access
  and a timeout. A grounding check verifies every number in the narrative against the result rows. A deterministic
  engine answers when no model is available, and the UI always shows which engine answered.
- **ML:** Isolation Forest with robust-z explanations, a time-series anomaly baseline, and model selection across
  four forecasters on a chronological holdout. The system refuses to forecast when history is insufficient.
- **Reporting:** PDF (ReportLab, with charts), Excel and CSV reports.
- **Quality:** 89 backend tests run on both SQLite and PostgreSQL, including 30 SQL-injection and sandbox-escape
  cases; 24 frontend unit tests; and a Playwright E2E covering the whole journey from registration to PDF export.

## Engineering decisions worth discussing
- **"The model never produces numbers."** The LLM's role is limited to planning and wording. Validation, execution
  and grounding are deterministic, so a hallucination degrades to a template answer instead of a wrong figure.
- **Immutable originals plus versioned parquet:** cleaning is non-destructive and auditable, and every analysis states
  which version it used.
- **Honest analytics:** forecasts are labelled as estimates with holdout metrics, anomalies are framed as "review" and
  not "fraud", and an insight whose comparison is distorted by one spike month says so.
- **Testing found real bugs:** a SQLite write-lock under concurrent ML jobs, a 5× anomaly speed-up, timezone
  handling, misleading insight wording and palette misuse. All were fixed with regression tests.

## Stack
React 19, TypeScript, Vite, Tailwind, ECharts, TanStack Query · FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL,
DuckDB, Pandas, scikit-learn, statsmodels, sqlglot, ReportLab · Ollama · Pytest, Vitest, Playwright · Docker, Nginx.
