"""Deterministic analytics engine used when no LLM is available (or the LLM path fails).

It classifies the question into a supported intent, computes the answer from the real data with the
analytics engine (DuckDB SQL is shown to the user), and explains it with templates. If a question is
not understood it says so – it never invents numbers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from app.analytics import kpis
from app.analytics.engine import aggregate, pct_change, safe_div
from app.analytics.roles import dataset_kind


@dataclass
class DS:
    id: str
    name: str
    table: str
    df: pd.DataFrame
    roles: dict

    @property
    def kind(self) -> str:
        return dataset_kind(self.roles)


@dataclass
class Context:
    datasets: list[DS] = field(default_factory=list)

    def first(self, kind: str) -> DS | None:
        cands = [d for d in self.datasets if d.kind == kind]
        return max(cands, key=lambda d: len(d.df)) if cands else None

    def with_role(self, *roles: str) -> DS | None:
        cands = [d for d in self.datasets if all(d.roles.get(r) for r in roles)]
        return max(cands, key=lambda d: len(d.df)) if cands else None


SUPPORTED = [
    "Which product generates the highest revenue?",
    "Which products are performing poorly?",
    "Which region performs poorly?",
    "Which customers contribute the most revenue?",
    "What are my biggest expenses?",
    "What is my monthly revenue growth?",
    "Why is my profit decreasing?",
    "What is my total revenue and profit margin?",
    "What could be the expected revenue next quarter?",
    "Show revenue by category / channel",
]

def suggestions(ctx: Context, n: int = 6) -> list[str]:
    """Questions the deterministic engine can actually answer for the selected datasets."""
    kinds = {d.kind for d in ctx.datasets}
    out: list[str] = []
    if "sales" in kinds:
        s = ctx.first("sales")
        out += ["What is my total revenue and profit margin?", "Which product generates the highest revenue?" if s.roles.get("product") else None,
                "Which region performs poorly?" if s.roles.get("region") else None,
                "What is my monthly revenue growth?" if _months(s) >= 2 else None, "Why is my profit decreasing?"]
    if "expenses" in kinds:
        e = ctx.first("expenses")
        out += ["What is my total spend?", "What are my biggest expenses?",
                "Which vendors do I spend the most with?" if e.roles.get("vendor") else None,
                "How are my expenses trending?" if _months(e) >= 2 else None]
    out += ["Describe my data", "Are there unusual transactions?"]
    for d in ctx.datasets[:2]:
        dims = [c for c in d.df.columns if not pd.api.types.is_numeric_dtype(d.df[c]) and 1 < d.df[c].nunique() <= 50]
        measure = _main_measure(d)
        if dims and measure:
            out.append(f"Show {measure} by {dims[0]}")
    seen, uniq = set(), []
    for q in out:
        if q and q not in seen:
            seen.add(q)
            uniq.append(q)
    return uniq[:n]


def _months(d: DS) -> int:
    col = d.roles.get("date")
    if not col:
        return 0
    return int(pd.to_datetime(d.df[col], errors="coerce").dt.to_period("M").nunique())


def _main_measure(d: DS) -> str | None:
    for r in ("revenue", "expense", "cost", "quantity"):
        if d.roles.get(r):
            return d.roles[r]
    nums = [c for c in d.df.columns if pd.api.types.is_numeric_dtype(d.df[c]) and not pd.api.types.is_bool_dtype(d.df[c])
            and not re.search(r"(^|_| )(id|no|number|sr|serial|code)$", c.lower())]
    return max(nums, key=lambda c: float(pd.to_numeric(d.df[c], errors="coerce").abs().sum())) if nums else None


INTENTS: list[tuple[str, list[str]]] = [
    ("overview", [r"what (is|'s|are) (the|this|my|in the|in my) (data|dataset|datasets|file|sheet)", r"\bdescribe\b",
                  r"(which|what) (columns|fields)", r"how many (rows|records|entries|transactions|invoices|lines)",
                  r"tell me about (the|this|my) (data|dataset|file)", r"explain (the|this|my) (data|dataset)", r"\bschema\b",
                  r"summar(y|ise|ize) (of )?(the|this|my) (data|dataset|file)", r"^what is the data\??$", r"^(data|dataset)\??$"]),
    ("vendors", [r"vendor", r"supplier", r"payee", r"\bparty\b"]),
    ("forecast", [r"forecast", r"predict", r"next (quarter|month|year)", r"expected (revenue|sales)", r"projection", r"future"]),
    ("why_profit", [r"why.*(profit|margin|earning)", r"(profit|margin).*(decreas|declin|drop|fall|down|lower)", r"what.*(hurt|driv).*profit"]),
    ("expense_breakdown", [r"(biggest|largest|top|main|highest).*(expense|cost|spend)", r"expense.*(breakdown|by department|by category)",
                           r"where.*(money|spend)", r"(department|category).*expense"]),
    ("expense_growth", [r"expense.*(grow|increase|trend|change)", r"(grow|increase).*expense"]),
    ("anomalies", [r"anomal", r"unusual", r"outlier", r"abnormal", r"strange"]),
    ("low_products", [r"(worst|poor|low|weak|least|bottom|under).*(product|item|sku)", r"(product|item).*(poor|worst|low|least|underperform)"]),
    ("top_products", [r"(product|item|sku).*(highest|most|best|top)", r"(best|top|highest).*(product|item|sku|selling)"]),
    ("region", [r"region", r"territor", r"area", r"geograph"]),
    ("top_customers", [r"customer", r"client", r"account"]),
    ("growth", [r"growth", r"grow", r"month.over.month", r"\bmom\b", r"year.over.year", r"\byoy\b", r"trend"]),
    ("summary", [r"total (revenue|sales|spend|expense|purchase|amount)", r"how much", r"profit margin", r"gross profit", r"summary",
                 r"overview", r"kpi", r"revenue", r"total"]),
]


def classify(question: str) -> str | None:
    q = question.lower()
    for intent, pats in INTENTS:
        if any(re.search(p, q) for p in pats):
            return intent
    return None


def _money(v) -> str:
    if v is None:
        return "n/a"
    return f"{v:,.2f}" if abs(v) < 1000 else f"{v:,.0f}"


def _answer(text: str, ds: list[DS], plan: list[str], calc: str, res: dict | None = None, chart: dict | None = None,
            followups: list[str] | None = None, extra_rows: dict | None = None) -> dict:
    out = {
        "engine": "deterministic", "answer": text, "plan": plan, "calculation": calc,
        "datasets": [{"id": d.id, "name": d.name, "table": d.table} for d in ds],
        "sql": res.get("sql") if res else None,
        "columns": (extra_rows or res or {}).get("columns", []), "rows": (extra_rows or res or {}).get("rows", [])[:100],
        "chart": chart, "followups": followups or [],
    }
    if out["sql"]:
        for d in ds:  # show the SQL against the user's table name instead of the internal alias
            out["sql"] = out["sql"].replace("FROM data", f"FROM {d.table}", 1)
    return out


def _not_available(msg: str, followups: list[str] | None = None) -> dict:
    return {"engine": "deterministic", "answer": msg, "plan": [], "calculation": None, "datasets": [], "sql": None,
            "columns": [], "rows": [], "chart": None, "followups": followups if followups is not None else SUPPORTED[:4],
            "unanswerable": True}


def _rank_dim(ctx: Context, role: str, desc: bool, label: str, limit: int = 10):
    d = ctx.with_role("revenue", role)
    if not d:
        return None, None
    measures = [{"column": d.roles["revenue"], "agg": "sum", "alias": "revenue"}]
    if d.roles.get("cost"):
        measures.append({"column": d.roles["cost"], "agg": "sum", "alias": "cost"})
    res = aggregate(d.df, {"dimensions": [d.roles[role]], "measures": measures, "sort": {"by": "revenue", "desc": desc}, "limit": limit})
    total = float(pd.to_numeric(d.df[d.roles["revenue"]], errors="coerce").sum())
    for r in res["rows"]:
        r["share_pct"] = round(100 * (r["revenue"] or 0) / total, 2) if total else None
        if "cost" in r:
            r["profit"] = round((r["revenue"] or 0) - (r["cost"] or 0), 2)
            r["margin_pct"] = round(100 * r["profit"] / r["revenue"], 2) if r["revenue"] else None
    res["columns"] = list(res["rows"][0].keys()) if res["rows"] else res["columns"]
    return d, res


def top_products(ctx: Context, q: str) -> dict:
    d, res = _rank_dim(ctx, "product", True, "product")
    if not d:
        return _not_available("I need a dataset with a product column and a revenue column to answer this.")
    p = d.roles["product"]
    top = res["rows"][0]
    txt = (f"**{top[p]}** generates the highest revenue: {_money(top['revenue'])} ({top['share_pct']:.1f}% of total revenue)."
           + (f" Its gross margin is {top['margin_pct']:.1f}%." if top.get("margin_pct") is not None else ""))
    if len(res["rows"]) > 2:
        txt += f" It is followed by {res['rows'][1][p]} ({_money(res['rows'][1]['revenue'])}) and {res['rows'][2][p]} ({_money(res['rows'][2]['revenue'])})."
    return _answer(txt, [d], [f"Use dataset '{d.name}'", f"Group by {p}", f"Sum {d.roles['revenue']} as revenue", "Sort descending, top 10"],
                   f"Revenue per product = SUM({d.roles['revenue']}) grouped by {p}; share = product revenue ÷ total revenue × 100",
                   res, {"type": "hbar", "x": p, "y": ["revenue"]},
                   ["Which products are performing poorly?", "Show revenue by category", "Which region performs poorly?"])


def low_products(ctx: Context, q: str) -> dict:
    d, res = _rank_dim(ctx, "product", False, "product")
    if not d:
        return _not_available("I need a dataset with a product column and a revenue column to answer this.")
    p = d.roles["product"]
    rows = res["rows"]
    names = ", ".join(f"{r[p]} ({_money(r['revenue'])}, {r['share_pct']:.2f}%)" for r in rows[:3])
    txt = f"The lowest-revenue products are {names}."
    neg = [r for r in rows if r.get("margin_pct") is not None and r["margin_pct"] < 5]
    if neg:
        txt += f" {len(neg)} of the bottom 10 also have a gross margin below 5%."
    return _answer(txt, [d], [f"Group '{d.name}' by {p}", "Sum revenue (and cost)", "Sort ascending, bottom 10"],
                   f"Revenue per product = SUM({d.roles['revenue']}) grouped by {p}", res, {"type": "hbar", "x": p, "y": ["revenue"]},
                   ["Which product generates the highest revenue?", "What is my profit margin?"])


def region(ctx: Context, q: str) -> dict:
    d, res = _rank_dim(ctx, "region", True, "region", 50)
    if not d:
        return _not_available("I need a dataset with a region column and a revenue column to answer this.")
    r_col = d.roles["region"]
    rows = res["rows"]
    best, worst = rows[0], rows[-1]
    txt = (f"**{worst[r_col]}** is the weakest region with {_money(worst['revenue'])} in revenue ({worst['share_pct']:.1f}% of the total); "
           f"**{best[r_col]}** leads with {_money(best['revenue'])} ({best['share_pct']:.1f}%).")
    # recent momentum per region (last 3 complete months vs prior 3)
    if d.roles.get("date"):
        from app.analytics.insights import regional_trend_insights
        tr = regional_trend_insights(d.df, d.roles)
        if tr:
            txt += f" Momentum check: {tr[0]['explanation']}"
    return _answer(txt, [d], [f"Group '{d.name}' by {r_col}", "Sum revenue", "Compare shares; check last 3 vs prior 3 months"],
                   f"Revenue per region = SUM({d.roles['revenue']}) grouped by {r_col}", res, {"type": "bar", "x": r_col, "y": ["revenue"]},
                   ["Why is my profit decreasing?", "Show monthly revenue by region"])


def top_customers(ctx: Context, q: str) -> dict:
    d, res = _rank_dim(ctx, "customer", True, "customer")
    if not d:
        return _not_available("I need a dataset with a customer column and a revenue column to answer this.")
    c = d.roles["customer"]
    rows = res["rows"]
    share10 = sum(r["share_pct"] or 0 for r in rows)
    txt = (f"Your top customer is **{rows[0][c]}** with {_money(rows[0]['revenue'])} ({rows[0]['share_pct']:.2f}% of revenue). "
           f"The top 10 customers together contribute {share10:.1f}% of total revenue.")
    return _answer(txt, [d], [f"Group '{d.name}' by {c}", "Sum revenue", "Top 10 and their share of total"],
                   f"Customer revenue = SUM({d.roles['revenue']}) by {c}; share = ÷ total revenue × 100", res,
                   {"type": "hbar", "x": c, "y": ["revenue"]}, ["What is my customer concentration risk?", "Which region performs poorly?"])


def _expense_ds(ctx: Context) -> DS | None:
    return ctx.first("expenses")


def overview(ctx: Context, q: str) -> dict:
    """Describe the selected datasets: size, columns, detected business meaning, period and headline totals."""
    parts, rows = [], []
    for d in sorted(ctx.datasets, key=lambda x: -len(x.df))[:4]:
        df = d.df
        kind = {"sales": "sales", "expenses": "expense / purchase", "customers": "customer", "products": "product"}.get(d.kind, "general")
        line = f"**{d.name}** is {'an' if kind[0] in 'aeiou' else 'a'} {kind} dataset with {len(df):,} rows and {df.shape[1]} columns"
        date = d.roles.get("date")
        if date:
            t = pd.to_datetime(df[date], errors="coerce").dropna()
            if len(t):
                line += f", covering {t.min():%Y-%m-%d} to {t.max():%Y-%m-%d}" if t.min() != t.max() else f", dated {t.min():%Y-%m-%d}"
        m = _main_measure(d)
        if m:
            line += f". Total {m}: {_money(float(pd.to_numeric(df[m], errors='coerce').sum()))}"
        nouns = {"vendor": "vendors", "expense_category": "expense categories", "product": "products", "region": "regions",
                 "customer": "customers", "department": "departments", "category": "categories"}
        for role in ("vendor", "expense_category", "product", "region", "customer", "department", "category"):
            col = d.roles.get(role)
            if col and m:
                g = pd.to_numeric(df[m], errors="coerce").groupby(df[col].astype(str).str.strip()).sum().sort_values(ascending=False)
                tot = float(pd.to_numeric(df[m], errors="coerce").sum())
                if len(g) and tot:
                    line += (f". It covers {df[col].nunique():,} {nouns[role]} (column “{col}”); the largest is "
                             f"{g.index[0]} with {_money(float(g.iloc[0]))} ({100 * g.iloc[0] / tot:.1f}% of the total)")
        line += "."
        labels = {"date": "date", "revenue": "revenue", "expense": "amount", "cost": "cost", "vendor": "vendor", "expense_category": "expense type",
                  "product": "product", "region": "region", "customer": "customer", "department": "department", "order_id": "invoice/order number"}
        key = [f"{lab}: {d.roles[r]}" for r, lab in labels.items() if d.roles.get(r)]
        if key:
            line += " Key columns – " + "; ".join(key) + "."
        others = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and c != m and c not in d.roles.values()
                  and not re.search(r"(^|_| )(id|no|number|sr|serial|code)$", c.lower())]
        if others:
            line += " Other numeric columns: " + ", ".join(others[:8]) + "."
        if date:
            t = pd.to_datetime(df[date], errors="coerce").dropna()
            if len(t) and t.dt.to_period("M").nunique() < 2:
                line += " All rows fall in one month, so trends and forecasts are not possible with this file."
        parts.append(line)
        for c in df.columns:
            role = next((r for r, v in d.roles.items() if v == c and not r.startswith("_")), None)
            s = df[c]
            rows.append({"dataset": d.name, "column": c,
                         "type": "date" if pd.api.types.is_datetime64_any_dtype(s) else "number" if pd.api.types.is_numeric_dtype(s) else "text",
                         "business_role": role, "missing_pct": round(100 * float(s.isna().mean()), 1), "distinct": int(s.nunique())})
    txt = " ".join(parts)
    if len(ctx.datasets) > 4:
        txt += f" ({len(ctx.datasets) - 4} more datasets not shown.)"
    return _answer(txt, ctx.datasets[:4], ["Read dataset metadata", "Detect business roles from column names and types", "Compute row counts, period and totals"],
                   "Totals = SUM of the main numeric measure; distinct counts per column", None, None,
                   suggestions(ctx, 4), {"columns": ["dataset", "column", "type", "business_role", "missing_pct", "distinct"], "rows": rows})


def vendors(ctx: Context, q: str) -> dict:
    d = ctx.with_role("vendor")
    if not d:
        return _not_available("I couldn't find a vendor/supplier column. Set the 'vendor' role under Dataset → Metric configuration.")
    v = d.roles["vendor"]
    amt = _main_measure(d)
    if not amt:
        return _not_available("The dataset with vendors has no numeric amount column.")
    desc = not re.search(r"(least|lowest|smallest|bottom)", q, re.I)
    res = aggregate(d.df, {"dimensions": [v], "measures": [{"column": amt, "agg": "sum", "alias": "amount"}, {"column": "*", "agg": "count", "alias": "transactions"}],
                           "sort": {"by": "amount", "desc": desc}, "limit": 15})
    total = float(pd.to_numeric(d.df[amt], errors="coerce").sum())
    for r in res["rows"]:
        r["share_pct"] = round(100 * (r["amount"] or 0) / total, 2) if total else None
    res["columns"] = [v, "amount", "transactions", "share_pct"]
    top = res["rows"][:3]
    top5 = sum((r["share_pct"] or 0) for r in res["rows"][:5]) if desc else None
    txt = (f"{'Top' if desc else 'Smallest'} vendors by {amt.lower()}: " +
           ", ".join(f"**{r[v]}** ({_money(r['amount'])}, {r['share_pct']:.1f}%, {r['transactions']} transactions)" for r in top) +
           f". Total {amt.lower()} across {d.df[v].nunique():,} vendors: {_money(total)}.")
    if top5 is not None:
        txt += f" The top 5 vendors account for {top5:.1f}% of the total."
    return _answer(txt, [d], [f"Use dataset '{d.name}'", f"Group by {v}", f"Sum {amt}, count transactions", "Sort and take top 15"],
                   f"Vendor spend = SUM({amt}) grouped by {v}; share = vendor spend ÷ total × 100", res, {"type": "hbar", "x": v, "y": ["amount"]},
                   ["What are my biggest expenses?", "Describe my data"])


def expense_summary(ctx: Context, q: str) -> dict | None:
    d = _expense_ds(ctx)
    if not d:
        return None
    amt = d.roles.get("expense") or d.roles.get("cost")
    s = pd.to_numeric(d.df[amt], errors="coerce")
    n = int(s.notna().sum())
    txt = f"Total {amt.lower()} in **{d.name}** is **{_money(float(s.sum()))}** across {n:,} transactions (average {_money(float(s.mean()))})."
    rows = [{"metric": f"Total {amt}", "value": round(float(s.sum()), 2)}, {"metric": "Transactions", "value": n},
            {"metric": "Average", "value": round(float(s.mean()), 2)}, {"metric": "Largest single transaction", "value": round(float(s.max()), 2)}]
    for col in d.df.columns:  # other money columns (e.g. taxable amount, taxes) – report their totals too
        if col != amt and pd.api.types.is_numeric_dtype(d.df[col]) and re.search(r"amount|tax|gst|vat|cgst|sgst|igst|total|value", col, re.I):
            rows.append({"metric": f"Total {col}", "value": round(float(pd.to_numeric(d.df[col], errors='coerce').sum()), 2)})
    for role in ("expense_category", "vendor", "department"):
        col = d.roles.get(role)
        if col:
            g = s.groupby(d.df[col].astype(str).str.strip()).sum().sort_values(ascending=False)
            txt += f" Largest {col.lower()}: {g.index[0]} ({_money(float(g.iloc[0]))}, {100 * g.iloc[0] / s.sum():.1f}%)."
    date = d.roles.get("date")
    if date:
        t = pd.to_datetime(d.df[date], errors="coerce").dropna()
        if len(t):
            txt += f" Period: {t.min():%Y-%m-%d} to {t.max():%Y-%m-%d}."
    res = aggregate(d.df, {"measures": [{"column": amt, "agg": "sum", "alias": "total"}, {"column": "*", "agg": "count", "alias": "transactions"}]})
    return _answer(txt, [d], [f"Use dataset '{d.name}'", f"Sum {amt}", "Count transactions", "Largest categories / vendors"],
                   f"Total = SUM({amt}); average = total ÷ transactions", res, None,
                   ["What are my biggest expenses?", "Which vendors do I spend the most with?" if d.roles.get("vendor") else "Describe my data"],
                   {"columns": ["metric", "value"], "rows": rows})


_AGG_WORDS = [("average", "avg"), ("avg", "avg"), ("mean", "avg"), ("median", "median"), ("maximum", "max"), ("max", "max"),
              ("highest", "max"), ("largest", "max"), ("minimum", "min"), ("min", "min"), ("lowest", "min"), ("smallest", "min"),
              ("count", "count"), ("number of", "count"), ("total", "sum"), ("sum", "sum"), ("how much", "sum")]


def _mentions(q: str, col: str) -> bool:
    name = re.sub(r"[_\s]+", " ", col.lower()).strip()
    return bool(name) and re.search(r"\b" + re.escape(name) + r"\b", re.sub(r"[_\s]+", " ", q.lower())) is not None


def column_metric(ctx: Context, q: str, strict: bool = False) -> dict | None:
    """'total / average / max <numeric column>' for any column named in the question (no grouping).

    strict: used for questions already classified as a KPI summary – plain totals of the revenue/cost/profit
    columns are left to the richer summary handler."""
    if re.search(r"\bby\b|\bper\b|\beach\b", q, re.I):
        return None
    agg = next((a for w, a in _AGG_WORDS if re.search(r"\b" + w + r"\b", q.lower())), "sum")
    ql = re.sub(r"\s+", " ", q.lower())
    for d in ctx.datasets:
        kpi_cols = {d.roles.get(r) for r in ("revenue", "cost", "profit")} - {None}
        cands = sorted((c for c in d.df.columns if pd.api.types.is_numeric_dtype(d.df[c]) and not pd.api.types.is_bool_dtype(d.df[c])
                        and _mentions(q, c) and not (strict and agg == "sum" and c in kpi_cols)), key=len, reverse=True)
        cols: list[str] = []
        for c in cands:  # "Invoice Amount" also contains "Amount": keep only columns not inside a longer match
            if not any(_mentions(o, c) for o in cols):
                cols.append(c)
        if not cols:
            continue
        # filters: category values named in the question ("for Travel - Airfare")
        filters: dict[str, str] = {}
        for c in d.df.columns:
            s = d.df[c]
            if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s) or s.nunique() > 500:
                continue
            vals = sorted({str(v).strip() for v in s.dropna().unique() if len(str(v).strip()) >= 3}, key=len, reverse=True)
            hit = next((v for v in vals if re.search(r"(?<![\w])" + re.escape(v.lower()) + r"(?![\w])", ql)), None)
            if hit:
                filters[c] = hit
        if not filters and re.search(r"\b(for|where|in|during|from|with|excluding|except|between|after|before)\b", ql):
            return None  # a condition we can't map – don't silently answer for all rows
        df = d.df
        for c, v in filters.items():
            df = df[df[c].astype(str).str.strip() == v]
        if df.empty:
            return None
        res = aggregate(df, {"measures": [{"column": c, "agg": agg, "alias": f"{agg}_{re.sub(r'[^a-z0-9]+', '_', c.lower()).strip('_')}"}
                                          for c in cols]})
        row = res["rows"][0] if res["rows"] else {}
        label = {"sum": "Total", "avg": "Average", "median": "Median", "max": "Maximum", "min": "Minimum", "count": "Count of"}[agg]
        where = " and ".join(f"{c} = {v}" for c, v in filters.items())
        parts = [f"{label} {c}: **{_money(v) if v is not None else 'n/a'}**" for c, v in zip(cols, row.values())]
        txt = "; ".join(parts) + f" – in **{d.name}**" + (f" where {where}" if where else "") + f" ({len(df):,} rows)."
        calc = ", ".join(f"{agg.upper()}({c})" for c in cols) + (f" WHERE {where}" if where else " over all rows")
        out = _answer(txt, [d], [f"Use dataset '{d.name}'"] + ([f"Filter {where}"] if where else []) + [calc], calc, res, None,
                      [f"Show {cols[0]} by {c}" for c in d.df.columns if not pd.api.types.is_numeric_dtype(d.df[c]) and 1 < d.df[c].nunique() <= 50][:2])
        if filters:
            out["sql"] = None  # the aggregate SQL shown would omit the filter; the plan states it instead
        return out
    return None


def expense_breakdown(ctx: Context, q: str) -> dict:
    d = _expense_ds(ctx)
    if not d:
        return _not_available("I couldn't find an expense dataset in the selected data. Upload one (e.g. Expenses.xlsx) or set the 'expense' role.")
    amt = d.roles.get("expense") or d.roles.get("cost")
    dim = d.roles.get("department") or d.roles.get("expense_category") or d.roles.get("category") or d.roles.get("vendor")
    if not dim:
        return _not_available("The expense dataset has no department, category or vendor column to break down by.")
    res = aggregate(d.df, {"dimensions": [dim], "measures": [{"column": amt, "agg": "sum", "alias": "amount"}], "sort": {"by": "amount", "desc": True}})
    total = sum(r["amount"] or 0 for r in res["rows"])
    for r in res["rows"]:
        r["share_pct"] = round(100 * r["amount"] / total, 2) if total else None
    top = res["rows"][:3]
    txt = f"Your biggest expenses by {dim.lower()} are " + ", ".join(f"**{r[dim]}** ({_money(r['amount'])}, {r['share_pct']:.1f}%)" for r in top) + \
          f". Total expenses: {_money(total)}."
    cat = d.roles.get("expense_category")
    extra = None
    if cat and cat != dim:
        res2 = aggregate(d.df, {"dimensions": [cat], "measures": [{"column": amt, "agg": "sum", "alias": "amount"}], "sort": {"by": "amount", "desc": True}, "limit": 3})
        txt += " Largest categories: " + ", ".join(f"{r[cat]} ({_money(r['amount'])})" for r in res2["rows"]) + "."
    res["columns"] = [dim, "amount", "share_pct"]
    return _answer(txt, [d], [f"Use dataset '{d.name}'", f"Group by {dim}", f"Sum {amt}", "Sort descending"],
                   f"Expense per {dim} = SUM({amt})", res, {"type": "donut", "x": dim, "y": ["amount"]},
                   ["How are my expenses trending?", "Why is my profit decreasing?"], extra)


def _monthly_res(d: DS, col: str, alias: str) -> dict:
    return aggregate(d.df, {"date_dimension": {"column": d.roles["date"], "grain": "month"},
                            "measures": [{"column": col, "agg": "sum", "alias": alias}], "limit": 5000})


def growth(ctx: Context, q: str) -> dict:
    d = ctx.with_role("revenue", "date")
    if not d:
        return _not_available("I need a dataset with a date column and a revenue column to calculate growth.")
    k = kpis.sales_kpis(d.df, d.roles)
    g = k["growth"].get("revenue") or {}
    if g.get("mom") is None:
        return _not_available("There are not enough complete months to calculate growth.")
    res = _monthly_res(d, d.roles["revenue"], "revenue")
    rows = res["rows"]
    for i, r in enumerate(rows):
        prev = rows[i - 1]["revenue"] if i else None
        r["mom_growth_pct"] = None if prev in (None, 0) else round(pct_change(r["revenue"], prev), 2)
    res["columns"] = ["period", "revenue", "mom_growth_pct"]
    vals = [r["mom_growth_pct"] for r in rows if r["mom_growth_pct"] is not None]
    if k["partial_month_excluded"] and vals:
        vals = vals[:-1]
    avg = sum(vals[-12:]) / len(vals[-12:]) if vals else None
    txt = (f"In {g['period']} (the latest complete month) revenue was {_money(g['current'])}, "
           f"a **{g['mom']:+.1f}%** change month-over-month")
    txt += f" and **{g['yoy']:+.1f}%** year-over-year." if g.get("yoy") is not None else "."
    if avg is not None:
        txt += f" Average monthly growth over the last 12 months: {avg:+.1f}%."
    if g.get("qoq") is not None:
        txt += f" The last 3 months were {g['qoq']:+.1f}% vs the 3 months before."
    if k["partial_month_excluded"]:
        txt += " (The final month is incomplete and was excluded from growth.)"
    return _answer(txt, [d], ["Aggregate revenue by month", "Exclude a trailing partial month", "Compute MoM, YoY, QoQ % change"],
                   "MoM % = (this month − last month) ÷ last month × 100", res, {"type": "line", "x": "period", "y": ["revenue"]},
                   ["What could be the expected revenue next quarter?", "Why is my profit decreasing?"])


def expense_growth(ctx: Context, q: str) -> dict:
    d = _expense_ds(ctx)
    if not d or not d.roles.get("date"):
        return _not_available("I need an expense dataset with a date column.")
    k = kpis.expense_kpis(d.df, d.roles)
    g = (k.get("growth") or {}).get("expenses") or {}
    if g.get("mom") is None or g.get("current") is None:
        return _not_available("There are not enough complete months in the expense data to calculate a trend (at least two are needed).",
                              ["What is my total spend?", "What are my biggest expenses?"])
    res = _monthly_res(d, k["amount_column"], "expenses")
    txt = f"Expenses in {g['period']} were {_money(g['current'])}, {g['mom']:+.1f}% vs the previous month"
    txt += f" and {g['yoy']:+.1f}% year-over-year." if g.get("yoy") is not None else "."
    if k.get("unusual_increases"):
        u = k["unusual_increases"][0]
        txt += f" The largest unusual increase is {u['value']} ({u['dimension']}): {_money(u['current'])} vs a 6-month average of {_money(u['baseline_avg'])}."
    return _answer(txt, [d], ["Aggregate expenses by month", "Compute MoM / YoY", "Compare categories to 6-month baseline"],
                   "MoM % = (this month − last month) ÷ last month × 100", res, {"type": "line", "x": "period", "y": ["expenses"]},
                   ["What are my biggest expenses?"])


def why_profit(ctx: Context, q: str) -> dict:
    s = ctx.with_role("revenue", "date")
    if not s or not (s.roles.get("cost") or s.roles.get("profit")):
        return _not_available("To explain profit changes I need a dataset with dates, revenue and cost (or profit) columns.")
    k = kpis.sales_kpis(s.df, s.roles)
    m = pd.DataFrame(k["monthly"]).set_index("period")
    if k["partial_month_excluded"]:
        m = m.iloc[:-1]
    if len(m) < 6:
        return _not_available("At least 6 complete months are needed to compare profit periods.")
    # compare last 3 complete months with the previous 3
    cur, prev = m.iloc[-3:], m.iloc[-6:-3]
    rows = []
    def line(metric, a, b):
        rows.append({"metric": metric, "previous_3m": round(b, 2), "last_3m": round(a, 2), "change": round(a - b, 2),
                     "change_pct": None if not b else round(100 * (a - b) / abs(b), 2)})
    line("Revenue", cur["revenue"].sum(), prev["revenue"].sum())
    if "cost" in m:
        line("Cost of sales", cur["cost"].sum(), prev["cost"].sum())
    line("Gross profit", cur["profit"].sum(), prev["profit"].sum())
    gm_cur = 100 * (safe_div(cur["profit"].sum(), cur["revenue"].sum()) or 0)
    gm_prev = 100 * (safe_div(prev["profit"].sum(), prev["revenue"].sum()) or 0)
    rows.append({"metric": "Gross margin %", "previous_3m": round(gm_prev, 2), "last_3m": round(gm_cur, 2),
                 "change": round(gm_cur - gm_prev, 2), "change_pct": None})
    used = [s]
    findings = []
    period = f"{cur.index[0]}–{cur.index[-1]} vs {prev.index[0]}–{prev.index[-1]}"
    rev_ch = rows[0]["change_pct"]
    gp = next(r for r in rows if r["metric"] == "Gross profit")
    findings.append(f"Revenue changed {rev_ch:+.1f}% and gross profit {gp['change_pct']:+.1f}% ({period}).")
    if abs(gm_cur - gm_prev) >= 0.5:
        findings.append(f"Gross margin moved from {gm_prev:.1f}% to {gm_cur:.1f}% ({gm_cur - gm_prev:+.1f} pp)"
                        + (" – costs or discounts grew faster than revenue." if gm_cur < gm_prev else "."))
    disc = next((c for c in s.df.columns if re.search(r"discount", c, re.I)), None)
    if disc and s.roles.get("date"):
        t = pd.to_datetime(s.df[s.roles["date"]], errors="coerce").dt.strftime("%Y-%m")
        dc = pd.to_numeric(s.df[disc], errors="coerce")
        a, b = dc[t.isin(cur.index)].mean(), dc[t.isin(prev.index)].mean()
        if pd.notna(a) and pd.notna(b) and abs(a - b) > 0.005:
            findings.append(f"Average {disc.lower()} rose from {b:.1%} to {a:.1%}." if a > b else f"Average {disc.lower()} fell from {b:.1%} to {a:.1%}.")
            rows.append({"metric": f"Average {disc}", "previous_3m": round(b, 4), "last_3m": round(a, 4), "change": round(a - b, 4), "change_pct": None})
    e = _expense_ds(ctx)
    if e and e.roles.get("date"):
        amt = e.roles.get("expense") or e.roles.get("cost")
        et = pd.to_datetime(e.df[e.roles["date"]], errors="coerce").dt.strftime("%Y-%m")
        ev = pd.to_numeric(e.df[amt], errors="coerce")
        ea, eb = float(ev[et.isin(cur.index)].sum()), float(ev[et.isin(prev.index)].sum())
        if ea or eb:
            used.append(e)
            line("Operating expenses", ea, eb)
            line("Net operating profit", cur["profit"].sum() - ea, prev["profit"].sum() - eb)
            dim = e.roles.get("department") or e.roles.get("expense_category")
            if dim:
                by = ev.groupby([et, e.df[dim].astype(str)]).sum().unstack(fill_value=0)
                delta = (by.loc[by.index.isin(cur.index)].sum() - by.loc[by.index.isin(prev.index)].sum()).sort_values(ascending=False)
                top = delta.index[0]
                findings.append(f"Operating expenses changed {100 * (ea - eb) / eb:+.1f}%; the largest increase was **{top}** "
                                f"(+{_money(float(delta.iloc[0]))}).")
                cat = e.roles.get("expense_category")
                if cat and cat != dim:
                    mask = e.df[dim].astype(str) == top
                    byc = ev[mask].groupby([et[mask], e.df.loc[mask, cat].astype(str)]).sum().unstack(fill_value=0)
                    dc2 = (byc.loc[byc.index.isin(cur.index)].sum() - byc.loc[byc.index.isin(prev.index)].sum()).sort_values(ascending=False)
                    findings.append(f"Within {top}, {dc2.index[0]} increased the most (+{_money(float(dc2.iloc[0]))}).")
    net = next((r for r in rows if r["metric"] == "Net operating profit"), None)
    decreasing = (net or gp)["change"] < 0
    head = ("Profit **decreased**" if decreasing else "Profit did **not** decrease") + f" over the last three complete months ({period}). "
    if net:
        head += f"Net operating profit changed {net['change_pct']:+.1f}% ({_money(net['previous_3m'])} → {_money(net['last_3m'])}). "
    txt = head + " ".join(findings)
    if decreasing:
        txt += " Review the largest cost increases and discounting first."
    out = _answer(txt, used, ["Aggregate revenue, cost and profit by month", "Compare last 3 complete months with the prior 3",
                              "Decompose: revenue, cost of sales, margin, discounts, operating expenses by department"],
                  "Gross profit = Revenue − Cost of sales; Net operating profit = Gross profit − Operating expenses; "
                  "period comparison = last 3 complete months vs previous 3",
                  None, {"type": "bar", "x": "metric", "y": ["previous_3m", "last_3m"]},
                  ["What are my biggest expenses?", "How are my expenses trending?", "Which region performs poorly?"],
                  {"columns": ["metric", "previous_3m", "last_3m", "change", "change_pct"], "rows": rows})
    return out


def summary(ctx: Context, q: str) -> dict:
    d = ctx.with_role("revenue")
    if not d or (_expense_ds(ctx) and re.search(r"spend|expense|purchase|cost|invoice|paid|payable", q, re.I)):
        alt = expense_summary(ctx, q) or column_metric(ctx, q)
        if alt:
            if not d and re.search(r"revenue|sales|income|profit|margin", q, re.I):  # say so instead of silently substituting
                alt["answer"] = ("There is no revenue/sales column in the selected data, so revenue and margin can't be calculated. "
                                 "Here is the spend summary instead: " + alt["answer"])
            return alt
        if not d:
            return overview(ctx, q)
    k = kpis.sales_kpis(d.df, d.roles)
    t = k["totals"]
    measures = [{"column": d.roles["revenue"], "agg": "sum", "alias": "revenue"}]
    if d.roles.get("cost"):
        measures.append({"column": d.roles["cost"], "agg": "sum", "alias": "cost"})
    res = aggregate(d.df, {"measures": measures})
    txt = f"Total revenue is **{_money(t['revenue'])}** across {t['orders']:,} orders (average order value {_money(t['aov'])})."
    if t.get("gross_profit") is not None:
        txt += f" Gross profit is {_money(t['gross_profit'])}, a **{t['gross_margin_pct']:.1f}%** gross margin."
    if k.get("date_range"):
        txt += f" Period: {k['date_range']['start'][:10]} to {k['date_range']['end'][:10]}."
    rows = [{"metric": m, "value": t.get(key)} for m, key in (("Revenue", "revenue"), ("Cost of sales", "cost"), ("Gross profit", "gross_profit"),
                                                              ("Gross margin %", "gross_margin_pct"), ("Orders", "orders"), ("Average order value", "aov"))]
    return _answer(txt, [d], ["Sum revenue and cost", "Gross profit = revenue − cost", "Margin = profit ÷ revenue"],
                   kpis.DEFINITIONS["gross_profit"] + "; " + kpis.DEFINITIONS["gross_margin_pct"], res, None,
                   ["What is my monthly revenue growth?", "Which product generates the highest revenue?"],
                   {"columns": ["metric", "value"], "rows": rows})


def forecast(ctx: Context, q: str) -> dict:
    from app.ml.forecasting import forecast as run_forecast

    target_role = "expense" if re.search(r"expense|cost|spend", q, re.I) else "revenue"
    d = ctx.first("expenses") if target_role == "expense" else ctx.with_role("revenue", "date")
    if not d or not d.roles.get("date"):
        return _not_available("Forecasting needs a dataset with a date column and a numeric target (revenue or expenses).")
    col = d.roles.get(target_role) or d.roles.get("cost")
    horizon = 12 if "year" in q.lower() else 1 if re.search(r"next month", q, re.I) else 3
    fc = run_forecast(d.df, d.roles["date"], col, "month", horizon)
    if fc["status"] != "ok":
        return _not_available(f"I can't produce a reliable forecast: {fc.get('message')}")
    rows = fc["forecast"]
    txt = (f"**Estimate:** expected {col.lower()} for the next {horizon} month(s) is about **{_money(fc['forecast_total'])}** "
           f"(" + ", ".join(f"{r['period'][:7]}: {_money(r['value'])}" for r in rows[:3]) + "). "
           f"Model: {fc['best_model_label']}, chosen by lowest error on a {fc['test_size']}-month holdout "
           f"(MAE {_money(fc['metrics']['mae'])}, RMSE {_money(fc['metrics']['rmse'])}"
           + (f", MAPE {fc['metrics']['mape']:.1f}%" if fc["metrics"]["mape"] is not None else "") + "). "
           f"Approximate 95% range for the first month: {_money(rows[0]['lower'])} – {_money(rows[0]['upper'])}. "
           "This is a statistical estimate, not a guarantee.")
    hist = [{"period": h["period"], "actual": h["actual"], "forecast": None} for h in fc["history"][-12:]]
    chart_rows = hist + [{"period": r["period"], "actual": None, "forecast": r["value"]} for r in rows]
    return _answer(txt, [d], ["Aggregate target by month (drop partial month)", "Chronological train/test split",
                              "Fit moving average, linear regression, Holt-Winters, ARIMA", "Pick lowest RMSE, refit, forecast"],
                   "Holdout metrics: MAE = mean |error|, RMSE = √mean(error²), MAPE = mean |error ÷ actual| × 100", None,
                   {"type": "line", "x": "period", "y": ["actual", "forecast"]},
                   ["What is my monthly revenue growth?", "Why is my profit decreasing?"],
                   {"columns": ["period", "actual", "forecast"], "rows": chart_rows, "forecast": fc})


def anomalies(ctx: Context, q: str) -> dict:
    from app.ml.anomaly import detect_records

    d = ctx.with_role("revenue") or ctx.first("expenses")
    if not d:
        return _not_available("I need a dataset with a numeric amount column to look for anomalies.")
    feats = [d.roles[r] for r in ("revenue", "quantity", "cost", "expense") if d.roles.get(r)]
    ctxcols = [d.roles[r] for r in ("date", "order_id", "product", "customer", "vendor", "department", "expense_category", "region")
               if d.roles.get(r)]
    if not res_ok(d, feats):
        return _not_available("There are too few records to look for anomalies (at least 20 are needed).")
    res = detect_records(d.df, feats, 0.005, ctxcols, max_rows=20)
    top = res["anomalies"][:3]
    txt = (f"Isolation Forest flagged **{res['anomaly_count']}** of {res['total_records']:,} records as unusual "
           f"({res['severity_counts']['high']} high severity). Top examples: " + "; ".join(a["explanation"] for a in top) +
           ". These are statistical outliers to review – not evidence of fraud.")
    rows = [{**a["record"], "score": a["score"], "severity": a["severity"]} for a in res["anomalies"]]
    return _answer(txt, [d], ["Select numeric features", "Robust scaling", "Isolation Forest (150 trees)", "Rank by anomaly score"],
                   "Anomaly score = normalised Isolation Forest path-length score; robust z = (x − median) ÷ (1.4826 × MAD)", None, None,
                   ["Open the Anomaly Detection page for details"], {"columns": list(rows[0].keys()) if rows else [], "rows": rows})


def res_ok(d: DS, feats: list[str]) -> bool:
    return bool(feats) and len(d.df) >= 20


# words users say for a role -> the role whose column to group by
_ROLE_WORDS = {"vendor": "vendor", "supplier": "vendor", "party": "vendor", "payee": "vendor", "product": "product", "item": "product",
               "region": "region", "customer": "customer", "client": "customer", "category": "category", "department": "department",
               "nature": "expense_category", "expense head": "expense_category", "head": "expense_category", "month": "_month",
               "channel": "channel", "status": "status"}


def dimension_breakdown(ctx: Context, q: str) -> dict | None:
    """'<measure> by <column>' for any column (or role word such as 'vendor') mentioned after 'by' / 'per'."""
    ql = re.sub(r"[_\s]+", " ", q.lower())
    tail = re.split(r"\b(?:by|per|for each|across)\b", ql, maxsplit=1)
    after = tail[1] if len(tail) > 1 else ql
    for d in ctx.datasets:
        nums = [c for c in d.df.columns if pd.api.types.is_numeric_dtype(d.df[c]) and not pd.api.types.is_bool_dtype(d.df[c])]
        named = sorted((c for c in nums if _mentions(tail[0], c)), key=len, reverse=True)
        val = named[0] if named else _main_measure(d)
        if not val:
            continue
        dim = None
        for c in sorted(d.df.columns, key=len, reverse=True):  # explicit column name, longest match first
            if c != val and _mentions(after, c) and not (pd.api.types.is_numeric_dtype(d.df[c]) and not pd.api.types.is_bool_dtype(d.df[c])):
                dim = c
                break
        if dim is None:
            for word, role in _ROLE_WORDS.items():
                if re.search(r"\b" + word + r"s?\b", after):
                    if role == "_month" and d.roles.get("date"):
                        res = _monthly_res(d, val, "total")
                        return _answer(f"Monthly {val.lower()} in **{d.name}** over {len(res['rows'])} months; total {_money(sum(r['total'] or 0 for r in res['rows']))}.",
                                       [d], [f"Group '{d.name}' by month of {d.roles['date']}", f"Sum {val}"], f"SUM({val}) per month", res,
                                       {"type": "line", "x": "period", "y": ["total"]}, [])
                    dim = d.roles.get(role) or (d.roles.get("expense_category") if role == "category" else None)
                    if dim:
                        break
        if dim is None or d.df[dim].nunique() > 500:
            continue
        counting = bool(re.search(r"\bhow many\b|\bcount\b|\bnumber of\b|\bno\. of\b", ql)) and not named
        if counting:
            res = aggregate(d.df, {"dimensions": [dim], "measures": [{"column": "*", "agg": "count", "alias": "count"}],
                                   "sort": {"by": "count", "desc": True}, "limit": 50})
            if not res["rows"]:
                continue
            top = res["rows"][0]
            txt = (f"By {dim}, **{top[dim]}** has the most records ({top['count']:,} of {len(d.df):,}). "
                   + ", ".join(f"{r[dim]}: {r['count']:,}" for r in res["rows"][:8]) + ".")
            return _answer(txt, [d], [f"Group '{d.name}' by {dim}", "Count rows"], f"COUNT(*) grouped by {dim}", res,
                           {"type": "bar", "x": dim, "y": ["count"]}, [])
        res = aggregate(d.df, {"dimensions": [dim], "measures": [{"column": val, "agg": "sum", "alias": "total"}],
                               "sort": {"by": "total", "desc": True}, "limit": 50})
        if not res["rows"]:
            continue
        top = res["rows"][0]
        txt = (f"By {dim}, **{top[dim]}** has the highest total {val.lower()} ({_money(top['total'])}). "
               f"{len(res['rows'])} of {d.df[dim].nunique():,} groups shown.")
        return _answer(txt, [d], [f"Group '{d.name}' by {dim}", f"Sum {val}"], f"SUM({val}) grouped by {dim}", res,
                       {"type": "bar", "x": dim, "y": ["total"]}, [])
    return None


HANDLERS = {
    "top_products": top_products, "low_products": low_products, "region": region, "top_customers": top_customers,
    "expense_breakdown": expense_breakdown, "expense_growth": expense_growth, "growth": growth, "why_profit": why_profit,
    "summary": summary, "forecast": forecast, "anomalies": anomalies, "overview": overview, "vendors": vendors,
}


def answer(ctx: Context, question: str) -> dict:
    if not ctx.datasets:
        return _not_available("There are no ready datasets selected. Upload data or select datasets first.", [])
    sugg = suggestions(ctx)
    if re.search(r"\b(by|per|for each)\b", question.lower()):
        r = dimension_breakdown(ctx, question)
        if r:
            r["intent"] = "breakdown"
            return r
    intent = classify(question)
    if intent in (None, "summary"):  # a numeric column named explicitly beats the generic summary
        r = column_metric(ctx, question, strict=intent == "summary")
        if r:
            r["intent"] = "column_metric"
            return r
    if intent is None:
        return _not_available(
            "I couldn't map that question to a supported analysis without the AI model. "
            "Try one of: " + "; ".join(sugg) + ". (Install Ollama to enable free-form questions.)", sugg)
    out = HANDLERS[intent](ctx, question)
    if out.get("unanswerable"):
        out["followups"] = sugg
    out["intent"] = intent
    return out
