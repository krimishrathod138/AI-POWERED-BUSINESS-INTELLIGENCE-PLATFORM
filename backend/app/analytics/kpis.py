"""Business metrics computed from real uploaded data using detected/configured column roles.

Definitions (shown to users):
- Revenue            = SUM(revenue column)
- Cost of sales      = SUM(cost column)
- Gross profit       = Revenue − Cost of sales            (or SUM(profit column) when only profit exists)
- Gross margin %     = Gross profit / Revenue × 100
- Operating expenses = SUM(expense dataset amount) over the same months as the sales data
- Net operating profit = Gross profit − Operating expenses  (only when an expense dataset overlaps the sales period;
                         excludes tax, interest, depreciation unless present in the expense data)
Growth uses only *complete* months: a final month whose data ends before the 25th is treated as partial.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.analytics.engine import pct_change, safe_div
from app.analytics.profiler import json_safe

DEFINITIONS = {
    "revenue": "SUM of the revenue column",
    "cost": "SUM of the cost column (cost of goods sold)",
    "gross_profit": "Revenue − Cost of sales",
    "gross_margin_pct": "Gross profit ÷ Revenue × 100",
    "operating_expenses": "SUM of expense amounts in months covered by the sales data",
    "net_profit": "Gross profit − Operating expenses (before tax/interest unless included in expenses)",
    "aov": "Revenue ÷ number of orders",
    "mom": "Last complete month vs the previous month",
    "yoy": "Last complete month vs the same month one year earlier",
}


def roles_of(metric_config: dict | None) -> dict[str, str]:
    return {k: v for k, v in (metric_config or {}).items() if not k.startswith("_") and v}


def _r(v, nd: int = 2):
    v = json_safe(v)
    return round(v, nd) if isinstance(v, float) else v


def _month_frame(df: pd.DataFrame, date_col: str, values: dict[str, pd.Series]) -> pd.DataFrame:
    d = pd.DataFrame({"month": pd.to_datetime(df[date_col], errors="coerce").dt.to_period("M").dt.to_timestamp()})
    for k, s in values.items():
        d[k] = pd.to_numeric(s, errors="coerce")
    d = d.dropna(subset=["month"])
    return d.groupby("month").sum(numeric_only=True).sort_index()


def complete_months(m: pd.DataFrame, df: pd.DataFrame, date_col: str) -> tuple[pd.DataFrame, bool]:
    if m.empty:
        return m, False
    last = pd.to_datetime(df[date_col], errors="coerce").max()
    partial = bool(last is not pd.NaT and last.day < 25 and last.to_period("M").to_timestamp() == m.index[-1])
    return (m.iloc[:-1] if partial else m), partial


def _growth(m: pd.DataFrame, col: str) -> dict:
    out: dict = {"mom": None, "yoy": None, "qoq": None, "period": None}
    if col not in m or len(m) < 2:
        return out
    s = m[col]
    last = s.index[-1]
    out["period"] = last.strftime("%Y-%m")
    out["current"] = _r(s.iloc[-1])
    out["previous"] = _r(s.iloc[-2])
    out["mom"] = _r(pct_change(s.iloc[-1], s.iloc[-2]))
    ly = last - pd.DateOffset(years=1)
    if ly in s.index:
        out["yoy"] = _r(pct_change(s.iloc[-1], s.loc[ly]))
        out["same_month_last_year"] = _r(s.loc[ly])
    if len(s) >= 6:
        out["qoq"] = _r(pct_change(s.iloc[-3:].sum(), s.iloc[-6:-3].sum()))
    return out


def _breakdown(df: pd.DataFrame, dim: str, rev: str | None, cost: str | None, qty: str | None, total_rev: float | None,
               limit: int | None = None) -> list[dict]:
    agg = {}
    if rev:
        agg["revenue"] = (rev, "sum")
    if cost:
        agg["cost"] = (cost, "sum")
    if qty:
        agg["quantity"] = (qty, "sum")
    if not agg:
        return []
    g = df.groupby(df[dim].astype(str), dropna=True).agg(**agg)
    g["records"] = df.groupby(df[dim].astype(str)).size()
    if rev and cost:
        g["profit"] = g["revenue"] - g["cost"]
        g["margin_pct"] = np.where(g["revenue"] != 0, 100 * g["profit"] / g["revenue"].replace(0, np.nan), np.nan)
    if rev:
        g["share_pct"] = 100 * g["revenue"] / total_rev if total_rev else np.nan
        g = g.sort_values("revenue", ascending=False)
    if limit:
        g = g.head(limit)
    return [{"name": idx, **{k: _r(v) for k, v in row.items()}} for idx, row in g.iterrows()]


def sales_kpis(df: pd.DataFrame, roles: dict[str, str]) -> dict:
    rev, cost, profit_col = roles.get("revenue"), roles.get("cost"), roles.get("profit")
    qty, date = roles.get("quantity"), roles.get("date")
    num = lambda c: pd.to_numeric(df[c], errors="coerce") if c else None  # noqa: E731
    revenue = float(num(rev).sum()) if rev else None
    total_cost = float(num(cost).sum()) if cost else None
    if revenue is not None and total_cost is not None:
        gross = revenue - total_cost
    elif profit_col:
        gross = float(num(profit_col).sum())
    else:
        gross = None
    orders = int(df[roles["order_id"]].nunique()) if roles.get("order_id") else int(len(df))
    out: dict = {
        "totals": {
            "revenue": _r(revenue), "cost": _r(total_cost), "gross_profit": _r(gross),
            "gross_margin_pct": _r(None if gross is None else (safe_div(gross, revenue) or 0) * 100 if revenue else None),
            "orders": orders, "aov": _r(safe_div(revenue, orders)), "quantity": _r(float(num(qty).sum())) if qty else None,
            "records": int(len(df)),
            "customers": int(df[roles["customer"]].nunique()) if roles.get("customer") else None,
        },
        "definitions": DEFINITIONS, "roles": roles, "monthly": [], "growth": {}, "partial_month_excluded": False,
    }
    if date and (rev or cost or profit_col):
        vals = {}
        if rev:
            vals["revenue"] = df[rev]
        if cost:
            vals["cost"] = df[cost]
        if profit_col and not (rev and cost):
            vals["profit"] = df[profit_col]
        vals["orders"] = pd.Series(1, index=df.index)
        m = _month_frame(df, date, vals)
        if rev and cost:
            m["profit"] = m["revenue"] - m["cost"]
        if "profit" in m and "revenue" in m:
            m["margin_pct"] = 100 * m["profit"] / m["revenue"].replace(0, np.nan)
        out["monthly"] = [{"period": i.strftime("%Y-%m"), **{k: _r(v) for k, v in row.items()}} for i, row in m.iterrows()]
        mc, partial = complete_months(m, df, date)
        out["partial_month_excluded"] = partial
        out["growth"] = {k: _growth(mc, k) for k in ("revenue", "cost", "profit", "margin_pct") if k in mc}
        dates = pd.to_datetime(df[date], errors="coerce")
        out["date_range"] = {"start": json_safe(dates.min()), "end": json_safe(dates.max())}
    total_rev = revenue or None
    for dim_role, key in (("product", "products"), ("region", "regions"), ("category", "categories"),
                          ("channel", "channels"), ("segment", "segments")):
        if roles.get(dim_role):
            out[key] = _breakdown(df, roles[dim_role], rev, cost, qty, total_rev)
    if "products" in out:
        out["top_products"] = out["products"][:10]
        out["low_products"] = sorted(out["products"], key=lambda r: r.get("revenue") or 0)[:10]
    if roles.get("customer") and rev:
        cust = _breakdown(df, roles["customer"], rev, cost, None, total_rev)
        out["top_customers"] = cust[:10]
        n = len(cust)
        top20 = cust[: max(1, n // 5)]
        out["concentration"] = {
            "customers": n,
            "top10_share_pct": _r(sum(c["share_pct"] or 0 for c in cust[:10])),
            "top20pct_share_pct": _r(sum(c["share_pct"] or 0 for c in top20)),
        }
    return out


def expense_kpis(df: pd.DataFrame, roles: dict[str, str]) -> dict:
    amt = roles.get("expense") or roles.get("cost") or roles.get("revenue")
    if not amt:
        return {"available": False, "reason": "No expense amount column detected. Configure the 'expense' role."}
    date = roles.get("date")
    s = pd.to_numeric(df[amt], errors="coerce")
    out: dict = {"available": True, "amount_column": amt, "totals": {"expenses": _r(float(s.sum())), "records": int(len(df)),
                                                                      "average": _r(float(s.mean()))}}
    for dim_role, key in (("department", "departments"), ("expense_category", "categories"), ("category", "categories")):
        col = roles.get(dim_role)
        if col and key not in out:
            g = s.groupby(df[col].astype(str)).sum().sort_values(ascending=False)
            tot = float(s.sum()) or None
            out[key] = [{"name": k, "amount": _r(v), "share_pct": _r(100 * v / tot if tot else None)} for k, v in g.items()]
    tot = float(s.sum()) or None
    if roles.get("vendor"):
        v = df[roles["vendor"]].astype(str).str.strip()
        g = s.groupby(v).agg(["sum", "count"]).sort_values("sum", ascending=False)
        out["vendors"] = [{"name": k, "amount": _r(r["sum"]), "transactions": int(r["count"]),
                           "share_pct": _r(100 * r["sum"] / tot if tot else None)} for k, r in g.head(15).iterrows()]
        out["vendor_concentration"] = {
            "vendors": int(len(g)),
            "top1_share_pct": _r(100 * g["sum"].iloc[0] / tot) if tot and len(g) else None,
            "top5_share_pct": _r(100 * g["sum"].head(5).sum() / tot) if tot and len(g) else None,
        }
        out["totals"]["vendors"] = int(len(g))
    ctx_cols = [roles[r] for r in ("date", "vendor", "expense_category", "department", "category", "order_id") if roles.get(r)]
    top = df.assign(_amt=s).nlargest(10, "_amt")
    out["largest_transactions"] = [{**{c: (r[c].strftime("%Y-%m-%d") if hasattr(r[c], "strftime") and pd.notna(r[c]) else
                                            (None if pd.isna(r[c]) else r[c])) for c in ctx_cols}, "amount": _r(r["_amt"]),
                                    "share_pct": _r(100 * r["_amt"] / tot if tot else None)} for _, r in top.iterrows()]
    if date:
        m = _month_frame(df, date, {"expenses": df[amt]})
        out["monthly"] = [{"period": i.strftime("%Y-%m"), "expenses": _r(r["expenses"])} for i, r in m.iterrows()]
        mc, partial = complete_months(m, df, date)
        out["partial_month_excluded"] = partial
        out["growth"] = {"expenses": _growth(mc, "expenses")}
        out["unusual_increases"] = unusual_increases(df, amt, date, [roles.get("department"), roles.get("expense_category") or roles.get("category")])
        if mc.shape[0] and roles.get("department"):
            months = pd.to_datetime(df[date], errors="coerce").dt.to_period("M").dt.to_timestamp()
            pivot = s.groupby([months, df[roles["department"]].astype(str)]).sum().unstack(fill_value=0)
            pivot = pivot.loc[pivot.index.isin(mc.index)]
            out["monthly_by_department"] = {
                "periods": [i.strftime("%Y-%m") for i in pivot.index],
                "series": {c: [_r(v) for v in pivot[c].values] for c in pivot.columns},
            }
    return out


def unusual_increases(df: pd.DataFrame, amt: str, date: str, dims: list[str | None], threshold_pct: float = 30.0) -> list[dict]:
    """Compare the last complete month with the trailing 6-month average per dimension value."""
    out = []
    months = pd.to_datetime(df[date], errors="coerce").dt.to_period("M").dt.to_timestamp()
    s = pd.to_numeric(df[amt], errors="coerce")
    full = _month_frame(df, date, {"v": df[amt]})
    full, _ = complete_months(full, df, date)
    if len(full) < 4:
        return out
    last = full.index[-1]
    window = full.index[-7:-1]
    for dim in [d for d in dims if d]:
        p = s.groupby([months, df[dim].astype(str)]).sum().unstack(fill_value=0)
        if last not in p.index:
            continue
        base = p.loc[p.index.isin(window)].mean()
        cur = p.loc[last]
        for k in p.columns:
            b, c = float(base.get(k, 0)), float(cur.get(k, 0))
            ch = pct_change(c, b)
            if ch is not None and ch >= threshold_pct and (c - b) > 0.01 * float(full["v"].iloc[-1]):
                out.append({"dimension": dim, "value": k, "period": last.strftime("%Y-%m"), "current": _r(c),
                            "baseline_avg": _r(b), "increase": _r(c - b), "change_pct": _r(ch)})
    out.sort(key=lambda x: -(x["increase"] or 0))
    return out[:15]


def customer_kpis(df: pd.DataFrame, roles: dict[str, str]) -> dict:
    cust, date, rev = roles.get("customer"), roles.get("date"), roles.get("revenue")
    if not cust:
        return {"available": False, "reason": "No customer column detected."}
    out: dict = {"available": True, "total_customers": int(df[cust].nunique())}
    if roles.get("segment"):
        vc = df.drop_duplicates(cust)[roles["segment"]].astype(str).value_counts()
        out["segments"] = [{"name": k, "customers": int(v)} for k, v in vc.items()]
    if not date:
        return out
    d = pd.DataFrame({"c": df[cust].astype(str), "t": pd.to_datetime(df[date], errors="coerce")})
    d["v"] = pd.to_numeric(df[rev], errors="coerce") if rev else 1.0
    d = d.dropna(subset=["t"])
    d["m"] = d["t"].dt.to_period("M").dt.to_timestamp()
    first = d.groupby("c")["m"].min()
    d["is_new"] = d["m"] == d["c"].map(first)
    per = d.groupby("m").apply(lambda g: pd.Series({
        "new": g.loc[g["is_new"], "c"].nunique(), "returning": g.loc[~g["is_new"], "c"].nunique()}), include_groups=False)
    out["monthly_new_vs_returning"] = [{"period": i.strftime("%Y-%m"), "new": int(r["new"]), "returning": int(r["returning"])}
                                       for i, r in per.iterrows()]
    orders = d.groupby("c").agg(orders=("t", "size"), revenue=("v", "sum"), first=("t", "min"), last=("t", "max"))
    out["repeat_customer_rate_pct"] = _r(100 * (orders["orders"] > 1).mean())
    if rev:
        lifespan_days = (orders["last"] - orders["first"]).dt.days
        out["clv"] = {
            "method": "Historical CLV = total revenue per customer over the observed period",
            "average": _r(orders["revenue"].mean()), "median": _r(orders["revenue"].median()),
            "avg_orders_per_customer": _r(orders["orders"].mean()),
            "avg_order_value": _r(safe_div(orders["revenue"].sum(), orders["orders"].sum())),
            "avg_lifespan_days": _r(lifespan_days.mean()),
        }
        out["rfm_segments"] = rfm_segments(orders, d["t"].max())
    return out


def rfm_segments(orders: pd.DataFrame, as_of: pd.Timestamp) -> list[dict]:
    """Rule-based RFM segmentation using quintile scores (1–5)."""
    if len(orders) < 10:
        return []
    rec = (as_of - orders["last"]).dt.days
    score = lambda s, asc: pd.qcut(s.rank(method="first", ascending=asc), 5, labels=[1, 2, 3, 4, 5]).astype(int)  # noqa: E731
    R, F, M = score(rec, False), score(orders["orders"], True), score(orders["revenue"], True)

    def label(r, f, m):
        if r >= 4 and f >= 4 and m >= 4:
            return "Champions"
        if r >= 3 and f >= 3:
            return "Loyal"
        if r >= 4 and f <= 2:
            return "New / Promising"
        if r <= 2 and (f >= 3 or m >= 4):
            return "At Risk"
        if r <= 2:
            return "Hibernating"
        return "Needs Attention"

    labels = pd.Series([label(r, f, m) for r, f, m in zip(R, F, M)], index=orders.index)
    g = orders.groupby(labels).agg(customers=("orders", "size"), revenue=("revenue", "sum"), avg_orders=("orders", "mean"))
    tot = g["revenue"].sum() or 1
    return [{"segment": k, "customers": int(r["customers"]), "revenue": _r(r["revenue"]),
             "revenue_share_pct": _r(100 * r["revenue"] / tot), "avg_orders": _r(r["avg_orders"])}
            for k, r in g.sort_values("revenue", ascending=False).iterrows()]


def net_profit(sales: dict, sales_df: pd.DataFrame, sales_roles: dict, exp_df: pd.DataFrame, exp_roles: dict) -> dict:
    """Combine gross profit from sales with operating expenses over overlapping complete months."""
    gross_available = sales["totals"].get("gross_profit") is not None
    sd, ed = sales_roles.get("date"), exp_roles.get("date")
    amt = exp_roles.get("expense") or exp_roles.get("cost")
    if not (gross_available and sd and ed and amt):
        return {"available": False, "reason": "Needs gross profit, dates in both datasets and an expense amount column."}
    sm = {r["period"]: r for r in sales["monthly"]}
    em = _month_frame(exp_df, ed, {"opex": exp_df[amt]})
    overlap = [p for p in (i.strftime("%Y-%m") for i in em.index) if p in sm]
    if overlap and sales.get("partial_month_excluded") and overlap[-1] == sales["monthly"][-1]["period"]:
        overlap = overlap[:-1]
    if not overlap:
        return {"available": False, "reason": "Sales and expense datasets do not cover the same months."}
    monthly = []
    for p in overlap:
        gp = sm[p].get("profit")
        opex = float(em.loc[pd.Timestamp(p + "-01"), "opex"])
        monthly.append({"period": p, "revenue": sm[p].get("revenue"), "gross_profit": gp, "operating_expenses": _r(opex),
                        "net_profit": _r(None if gp is None else gp - opex),
                        "net_margin_pct": _r(safe_div(None if gp is None else (gp - opex) * 100, sm[p].get("revenue")))})
    gp_tot = sum(m["gross_profit"] or 0 for m in monthly)
    opex_tot = sum(m["operating_expenses"] or 0 for m in monthly)
    rev_tot = sum(m["revenue"] or 0 for m in monthly)
    np_series = pd.DataFrame(monthly).set_index("period")
    return {
        "available": True, "definition": DEFINITIONS["net_profit"], "months": len(overlap),
        "period": {"start": overlap[0], "end": overlap[-1]},
        "gross_profit": _r(gp_tot), "operating_expenses": _r(opex_tot), "net_profit": _r(gp_tot - opex_tot),
        "net_margin_pct": _r(safe_div((gp_tot - opex_tot) * 100, rev_tot)),
        "monthly": monthly,
        "net_profit_growth": _growth(np_series.rename(index=lambda p: pd.Timestamp(p + "-01")), "net_profit"),
    }
