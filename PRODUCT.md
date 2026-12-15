# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Two audiences, weighted equally (confirmed):

- **Finance and accounts teams** at small and mid-size firms, and the consultants who serve them. They upload the
  registers they already keep (purchase/expense registers, sales exports, often messy accounting spreadsheets with
  title rows and totals) and need trustworthy answers quickly: where the money goes, which vendors and categories
  dominate, what changed this month, what looks unusual, what the next months may cost.
- **Evaluators of the product as a portfolio piece** (recruiters, prospective clients) who try it for a few minutes
  with demo data. First impression, clarity and credibility matter to them.

## Product Purpose

InsightIQ turns raw business spreadsheets into profiled, cleaned, versioned datasets, KPI dashboards, automated
insights, anomaly detection, forecasts, an AI data analyst and board-ready reports. Success: a user goes from an
uploaded file to a correct, explainable answer or report without writing SQL, and never sees a fabricated number.

## Positioning

Every number is computed from the user's own data and traceable to its calculation: AI answers come from validated,
read-only SQL (shown to the user) or a deterministic engine that says so; forecasts are labelled estimates; anomalies
are "unusual, not evidence of fraud". It runs on free, local tools (local LLM via Ollama, optional), so data never
has to leave the machine.

## Operating Context

- Desktop browser, long working sessions; light and dark themes both in use.
- Inputs: CSV/XLSX/XLS exports from accounting tools (e.g. purchase registers with GSTIN, invoice numbers, taxable
  amounts), sales extracts.
- Outputs: dashboards, PDF/Excel/CSV reports for management, AI answers with their SQL.
- Workspaces with roles (workspace admin, analyst, viewer).

## Capabilities and Constraints

- 21+ pages: landing, auth, workspaces, datasets, upload, profiling, cleaning, analytics explorer, dashboard builder,
  automated insights, anomaly detection, forecasting, AI analyst, executive summary, reports, export history,
  profile, settings, admin.
- Stack (existing): React 19, TypeScript, Vite, Tailwind CSS, Apache ECharts, TanStack Query; FastAPI backend.
- Must keep: all features, routes and wording-level product truth; WCAG 2.1 AA (automated axe audit in CI, light
  and dark); charts follow one axis, colour by entity, labelled estimates.
- Terminology: workspace, dataset, version, profile, measure, dimension, insight, anomaly, forecast (estimate).

## Brand Commitments

- Name: **InsightIQ** (fixed).
- Logo: the existing bar-chart mark (`frontend/src/components/Logo.tsx`, `frontend/public/favicon.svg`) stays.
- Everything else (type, colour, layout, illustration) may change: full redesign confirmed.
- Voice (from existing copy): plain, factual, honest about limits; no hype.

## Evidence on Hand

- Synthetic sample data: `data/sample/` (Sales_Sample_3k.csv, Sales_Report.xlsx, Expenses.xlsx,
  Purchase_Register_Demo.xlsx). All fictional.
- No testimonials, customer logos, pricing, benchmarks or press exist. Do not invent any.

## Product Principles

1. Truth over polish: never show a number that wasn't computed; label estimates and limits where they appear.
2. Answers first: the fastest path from a messy file to a clear answer wins.
3. Explain the calculation: SQL, model, method and assumptions are always one step away.
4. Calm under density: finance users scan a lot of numbers; hierarchy and restraint beat decoration.

## Accessibility & Inclusion

WCAG 2.1 AA in light and dark themes, keyboard-operable tables and controls, enforced by
`frontend/e2e/accessibility.spec.ts` (axe-core).
