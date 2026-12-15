# User guide

## Roles

| Role | Can |
|---|---|
| **Viewer** | view datasets, dashboards, insights, results and reports; ask the AI analyst |
| **Analyst** | everything a viewer can, plus upload, clean, build dashboards, run anomaly detection and forecasts, generate reports |
| **Workspace admin** | everything an analyst can, plus rename/delete the workspace and manage members and roles |
| **Super admin** | platform administration (users, audit log). This is the first registered account. |

## Page by page

**Dashboard.** Workspace business overview: revenue, gross profit and margin, net operating profit (when an expense
dataset exists), orders, customers, expenses and CLV, each with MoM/YoY deltas. Charts show monthly performance, regions,
top products, expenses by department and new vs returning customers. The last month is excluded from growth figures
when it is incomplete.

**Workspaces.** Create and switch workspaces (also from the top bar) and invite members by email with a role.
Data never crosses workspaces.

**Upload data.** Drop a CSV/XLSX/XLS file (≤ 50 MB). Check the preview and the inferred column types, choose a worksheet
for Excel files, name the dataset and import. Re-uploading an identical file shows a warning before creating a separate
dataset. The original file is kept unchanged.

**Datasets / Dataset preview.** Browse rows with search, sort and paging for any version. Download the original or a
version. Under *Metric configuration*, confirm or override which columns mean revenue, cost, quantity, date, region,
customer and so on. All KPIs use this mapping.

**Data profiling.** Quality score, missing cells, duplicates, per-column statistics, histograms, top values and
warnings.

**Data cleaning.** Pick an operation (fill missing, remove duplicates, rename, convert type, normalise dates,
standardise text, trim whitespace, replace values, filter rows, drop columns, handle outliers), **Preview** the
before/after effect, then **Apply** to create a new version. *Detected issues* suggest operations. *Versions* lets you
revert at any time. *Outlier investigation* shows IQR/z-score outliers. Flagging is the default because large values
are often legitimate.

**Analytics explorer.** Choose a date dimension and granularity, up to two group-by dimensions, measures with
aggregations, filters, a date range and sort. The result renders as any of 10 chart types and can be shown as a table
or exported to CSV/PNG. You can view the generated SQL, drill down by clicking a bar into another dimension, and use
the *Statistics* and *Correlation* tabs for descriptive statistics and a Pearson heatmap.

**Dashboard builder.** Create a dashboard and **Edit → Add widget**: title, dataset, width, query and chart type,
with a live preview. Set a drill-down hierarchy (e.g. Region → Category → Product) so viewers can click into it.
Global date and value filters apply to every widget whose dataset has that column. Save, duplicate, delete, export or
import as JSON.

**Automated insights.** Rule-based statistical findings (revenue/margin trends, concentration risk, lagging regions,
fast-growing expense categories, unusual periods), filterable by severity and category. Each comes with evidence and a
suggested investigation. Insights point where to look; they don't prove causes.

**Anomaly detection.** Choose features and the expected share of anomalies, then run. You get a scatter of normal
versus flagged records, unusual periods against a rolling baseline, and a table of flagged records with a plain-English
explanation (e.g. "Sales = 412,000 (31× the median), robust z = +34"). Severity is relative within the flagged set.
Flagged does **not** mean fraud.

**Predictive analytics.** Choose a target, date column, frequency and horizon. Four models are trained on all but the
most recent periods, scored on those held-out periods (MAE, RMSE, MAPE), and the best one forecasts with an approximate
interval. With too little history the page explains why it won't forecast.

**AI data analyst.** Ask questions such as "Which region has the highest profit margin?" or "Why did profit decrease?".
Each answer shows which engine produced it (local LLM or deterministic engine), the answer, a chart, the result table,
how it was calculated and the validated SQL, plus follow-up suggestions. If the data can't answer the question, the
analyst says so. You can limit the analyst to specific datasets.

**Executive summary.** Board-level KPIs, a narrative (AI-generated, or a template when no LLM is available, always
labelled), the verified facts it was built from, key risks and recommended investigations.

**Reports / Export history.** Generate PDF, Excel or CSV reports with chosen sections, then re-download or delete
them later.

**Profile / Settings / Administration.** Edit your name and title and change your password (other sessions are
signed out). Choose a light, dark or system theme. Settings also shows AI provider status. Super admins manage users
and view the audit log.

## 5-minute demo script

1. Run `python scripts/seed_demo.py` and sign in as `demo@insightiq.dev`.
2. **Dashboard:** revenue 148.4M, net operating profit and margins, all with deltas.
3. **Automated insights:** advertising spend surge, gross margin decline (discounting), revenue concentration, and a
   regional drop that is correctly attributed to a one-off spike month.
4. **Dashboard builder → Sales overview:** click *North* in "Revenue by region" to drill into categories, then products.
5. **AI data analyst:** ask "Why did profit decrease?" and open *How this was calculated* and the SQL.
6. **Anomaly detection:** run on *Sales*. The injected bulk orders appear at the top with explanations.
7. **Predictive analytics:** run a monthly forecast and compare the models table and the estimate disclaimer.
8. **Data cleaning:** select *Sales (data-quality test set)*, apply a suggested fix, then revert it.
9. **Reports:** generate a PDF.
