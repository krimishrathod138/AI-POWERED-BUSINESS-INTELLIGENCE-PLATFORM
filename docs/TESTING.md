# Testing & limitations

## Results (final run, 2026-12-15, Windows 11, Python 3.12.10, Node 24.20)

| Suite | Command | Result |
|---|---|---|
| Backend: SQLite | `cd backend; .venv\Scripts\python -m pytest` | **115 passed** (34 s) |
| Backend: PostgreSQL 16 (embedded `pgserver`) | `.venv\Scripts\python ../scripts/test_postgres.py` | **115 passed** (38 s) |
| Backend with the Redis-backed limiter + KPI cache | `$env:TEST_REDIS_URL='fakeredis://'; pytest` | **115 passed** (56 s) |
| Migrations | `alembic upgrade head` → `alembic check` → `alembic downgrade base` on SQLite; upgrade + check on PostgreSQL 16 | no drift |
| Frontend lint | `npm run lint` | 0 errors (60 warnings, mostly `no-explicit-any`, see limitations) |
| Frontend unit/component (Vitest + Testing Library) | `cd frontend; npm test` | **24 passed** |
| Type check + production build | `npm run build` | clean |
| End-to-end workflow (Playwright, real backend) | `npm run test:e2e` | **passed in Chromium, Firefox and WebKit** (1.5 min) |
| Accessibility (axe-core, WCAG 2.1 A/AA, every page, light + dark) | `npx playwright test accessibility` | **2 passed**: no serious/critical violations |
| Docker stack smoke test | CI job `docker` | not run locally (no Docker); its API steps were run against the local backend and passed |
| Full-app audit (every page as a new user) | `node e2e/audit.mjs <outDir> expenses` and `... sales` | no app errors in either scenario (see below) |

### What the backend suite covers
- **Auth:** registration, login, wrong password/unknown user (same message), token required, refresh rotation and reuse
  detection (family revocation), logout, reset (single use, sessions revoked), change password, browser login keeps
  the refresh token out of the JSON body (httpOnly cookie only).
- **Operations:** password-reset email via SMTP (sent after the response, no token in the response or logs, no email
  for unknown accounts); an import interrupted mid-way is resumed by the sweeper exactly once, stale model runs are
  failed, orphaned "processing" datasets don't stay stuck; Redis rate limiting shared across workers, fallback when
  Redis is down, KPI cache shared through Redis (as JSON) and surviving a Redis outage.
- **Tenant isolation & RBAC:** non-members get 404 on every workspace resource; viewers cannot write; last-admin
  protection; dashboard widgets cannot reference another workspace's dataset.
- **Ingestion:** CSV/XLSX/XLS, worksheet selection, signature and size validation, duplicate detection, original
  preserved byte-for-byte, path-traversal protection; accounting-style sheets (title rows above the header, totals and
  summary tables below the data) in XLSX and CSV; purchase-register role detection (vendor, nature of expense, invoice
  amount); re-import of a stored original into a new version.
- **Cleaning:** every operation, preview vs apply, versions, revert, outliers flagged rather than removed.
- **Analytics:** aggregation correctness, safe division, gross vs net profit, partial-month exclusion, KPIs against
  hand-computed values on the sample data, spike-inflated regional comparisons reported as such.
- **SQL safety (30 cases):** DDL/DML, multiple statements, `COPY`/`ATTACH`/`read_csv`/`pragma`, file and network
  functions, non-allow-listed tables, comment and case tricks are all rejected; LIMIT enforced; sandbox timeout;
  the sandbox cannot see files or other tables.
- **AI:** fake-LLM path (valid SQL, invalid SQL falling back to deterministic, ungrounded numbers replaced by a
  template), deterministic intents (including dataset overview, spend and vendor questions, column totals and "X by Y" breakdowns on
  expense-only data), dataset-aware suggestions, a single-month expense trend refused instead of crashing, unanswerable questions, executive summary fact/narrative separation.
- **ML:** chronological split with no leakage, metrics, refusal on short history, MAPE skipped on zero actuals,
  injected outliers found, severity spread on heavy-tailed data, "not evidence of fraud" note.
- **Reports:** PDF/XLSX/CSV generation, section validation, download, delete; an expense-only workspace gets spend,
  vendor and forecast sections, numbered without gaps.
- **Expense data:** KPIs (vendors, concentration, largest transactions), expense insights, serial-number columns typed as
  identifiers, grouped counts, empty dashboard filters ignored, forecasts of non-negative series never below zero.

### E2E workflow (`frontend/e2e/workflow.spec.ts`)
register → sign out → sign in → create workspace → upload `Sales_Sample_3k.csv` (preview + inferred types) →
import → profile (quality score, 3,000 rows) → clean (trim whitespace: preview → apply → v2) → business KPIs on the
dashboard → create a dashboard and add a widget with live preview → save → ask the AI analyst (answer + result table) →
run anomaly detection → run a forecast (estimate disclaimer) → generate and download a PDF → check export history.
The test also fails on any uncaught browser error.

### Bugs found and fixed during testing
- SQLite "database is locked" when two ML jobs overlapped: the job row was flushed and the transaction stayed open
  for the whole model run. It is now committed immediately, and SQLite has a 30 s busy timeout.
- Anomaly detection took 12 s on 50k rows (three scoring passes, row-by-row `iloc`). It now takes 2.3 s (one pass, vectorised).
- Severity was "high" for every flagged record on heavy-tailed data. It is now relative to the flagged score range.
- A "North is lagging (−63%)" insight was driven by a single bulk-order month. It is now detected and explained.
- Timestamps were shown in the wrong timezone (naive UTC from SQLite). They are now parsed as UTC.
- The "Other" series received a categorical hue. It is now neutral grey and doesn't use a palette slot.
- Default dataset pickers chose the small test extract. They now prefer the largest dataset of the right kind.
- Mojibake in two user-facing fallback strings and the sample-data notice was fixed.
- The refresh token was also returned in the login JSON, which made the httpOnly cookie pointless against XSS. It is now opt-in for API clients.
- A real purchase register was imported as column_1…column_21, so the AI analyst found no measure to work with. The sheet
  has a company title, a report title and a totals row above the header, and totals and "Particulars" tables below the data.
  Header and footer detection now find the real table. XLSX reading also uses calamine (50k-row file: 28.7 s → 3.1 s).
- The deterministic analyst assumed sales data. On expense data, "what is the data", "total spend" and vendor questions were
  unanswerable and suggestions were revenue-only. "How are my expenses trending?" raised a KeyError with one month of data.
- A workspace with only a purchase register looked half-broken: the home dashboard, automated insights, executive
  summary and reports were built for sales and stayed empty. They now show spend KPIs, spend by month/category,
  top vendors, vendor concentration, largest transactions and a spend forecast.
- A "Sr no" column was treated as a measure, so Explorer, Forecast and new dashboard widgets defaulted to summing serial
  numbers. Serial/row-number columns are now identifiers, and pickers default to the real amount column.
- A column named "Period" clashed with the monthly-bucket alias in DuckDB GROUP BY, so monthly charts were wrong.
- "How many invoices per X" summed amounts instead of counting rows; a half-filled dashboard filter emptied the widget preview.
- Report section numbers had gaps when sections were skipped (1, 4, 9 …), and spend forecasts showed negative lower
  bounds. Sections are now numbered consecutively, and forecasts of non-negative series are clipped at zero.

### Full-app audit (`frontend/e2e/audit.mjs`)
Signs up a new user, creates a workspace, uploads data, then visits every page and triggers its main action (profile,
clean, explorer run, dashboard + widget, insights, anomalies, forecast, 8 AI questions, executive summary, report).
It records console errors, failed API calls and error text on screen. The last runs of both scenarios showed only the expected
401 from the session probe during sign-up. Its keyword scan also flags forecast "estimate" disclaimers; that is intended text.

### Accessibility audit (`frontend/e2e/accessibility.spec.ts`)
Runs axe-core on the public pages and on every app page for a user with real data, in light and dark theme. The first run
found, and this round fixed: light-theme secondary text at 4.36:1 contrast (token darkened to ≥ 4.5:1), faint sidebar and
footer text, an account button whose accessible name didn't contain its visible text, a scrollable table that keyboard
users couldn't reach, and sortable column headers that only worked with a mouse.

### Continuous integration (`.github/workflows/ci.yml`)
Backend on SQLite and on PostgreSQL 16 + Redis 7 service containers (plus `alembic check`), frontend lint/types/unit/build,
a Docker job that builds both images, starts the Compose stack with `--wait` and smoke-tests it through nginx
(health, SPA routing, register → login → workspace → upload → import → KPIs), and the Playwright suite in Chromium,
Firefox and WebKit. **The workflow has not run yet**: the project has no GitHub remote. The first push will be its first run.

## Not verified on this machine

- **Docker / Compose / Nginx:** Docker isn't installed here (it needs WSL2, admin rights and more RAM than this laptop
  has spare). The images are built and run only by the CI `docker` job, which hasn't run yet (see above).
- **Real LLM (Ollama):** checked only by hand, with Ollama 0.40 and `qwen2.5:1.5b` on an 8 GB CPU-only laptop. Free-form
  questions on a purchase register took 20–30 s each. Grouped counts, GSTIN ranking and multi-column totals came back
  correct. In one answer the narrative had invented figures; the grounding check replaced them with verified values.
  In another, the model averaged "Taxable Amount" when asked for "invoice amount" (the SQL shown makes this visible).
  `qwen2.5:3b` was too slow on this machine (~3 tokens/s, runaway JSON output). That led to the `num_predict` cap and
  `engine_first` routing. Larger models (`llama3.1:8b`) are untested. Automated tests still use a fake provider.
- **Screen readers:** automated axe checks catch only part of WCAG; no one has used the app with NVDA/JAWS/VoiceOver.
- **Real SMTP server:** email sending is tested with a fake SMTP client (message, TLS, login, link, no secret in logs),
  not against a real mail provider.
- **Real Redis server:** tested with `fakeredis` locally; the CI PostgreSQL leg uses a real Redis 7 container.

## Known limitations

- With `REDIS_URL` set (Compose does this), rate limits and the KPI cache are shared by all workers; without it they
  are per process. The parsed-dataframe cache is always per process (it only speeds up repeated reads).
- Dataset processing runs as in-process background tasks, not a separate queue (Celery/RQ). Jobs are recorded in the
  database: a sweeper (at startup and every minute) re-runs imports interrupted by a restart, from the stored original,
  once they've been "running" for 10 minutes (`JOB_STALE_MINUTES`). Interrupted anomaly/forecast runs are marked failed.
- Password-reset emails need `SMTP_HOST`. Without it, development shows the reset link in the app, and production can't
  send one (a warning is logged at startup).
- Lint reports 48 `no-explicit-any` warnings (dynamic dataset rows, ECharts callback params). They're tracked as tech
  debt rather than errors.
- Datasets are loaded into memory (Pandas/DuckDB). The 50 MB upload limit keeps this comfortable; much larger data
  would need DuckDB on parquet without Pandas, or a warehouse.
- Forecast intervals are approximate (model-native for ARIMA/Holt-Winters, residual-based otherwise), and only
  univariate models are offered.
- Anomaly severity is relative to the other flagged records in the same run, not an absolute risk score.
- The deterministic AI engine understands a fixed set of question patterns. Anything else gets an honest "can't answer" response.
- Charts use modular ECharts imports (620 kB, 211 kB gzipped, down from 1.1 MB / 379 kB). A new chart type or
  component must be registered in `src/charts/EChart.tsx`, or it won't render.
