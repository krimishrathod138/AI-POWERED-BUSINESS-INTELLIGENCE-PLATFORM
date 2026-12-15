"""Rule-based + statistical business insights. Every insight carries its evidence.

source = "statistical" for all insights produced here. AI interpretations (if any) are produced
separately by the AI layer and labelled source = "ai".
"""
from __future__ import annotations

import uuid

import numpy as np
import pandas as pd

from app.analytics.engine import correlation


def _fmt(v, pct=False):
    if v is None:
        return "n/a"
    return f"{v:+.1f}%" if pct else f"{v:,.0f}"


def _ins(category, title, explanation, severity, metrics, evidence, suggestion, dataset=None):
    return {"id": uuid.uuid4().hex[:12], "category": category, "title": title, "explanation": explanation,
            "severity": severity, "metrics": metrics, "evidence": evidence, "suggested_investigation": suggestion,
            "source": "statistical", "dataset": dataset}


def sales_insights(sales: dict, dataset: dict | None = None) -> list[dict]:
    out: list[dict] = []
    g = sales.get("growth", {})
    rg = g.get("revenue") or {}
    if rg.get("mom") is not None:
        mom = rg["mom"]
        if abs(mom) >= 5:
            up = mom > 0
            out.append(_ins(
                "revenue", f"Revenue {'increased' if up else 'decreased'} {abs(mom):.1f}% month-over-month",
                f"Revenue in {rg['period']} was {_fmt(rg['current'])} vs {_fmt(rg['previous'])} the previous month.",
                "positive" if up else ("critical" if mom <= -15 else "warning"),
                {"current": rg["current"], "previous": rg["previous"], "mom_pct": mom, "yoy_pct": rg.get("yoy")},
                {"type": "series", "metric": "revenue", "data": sales.get("monthly", [])[-13:]},
                "Compare product, region and channel mix between the two months to find the drivers." if not up
                else "Check whether the increase is broad-based or driven by a few large orders.", dataset))
    if rg.get("yoy") is not None and abs(rg["yoy"]) >= 5:
        up = rg["yoy"] > 0
        out.append(_ins("revenue", f"Revenue is {abs(rg['yoy']):.1f}% {'above' if up else 'below'} the same month last year",
                        f"{rg['period']} revenue {_fmt(rg['current'])} vs {_fmt(rg.get('same_month_last_year'))} a year earlier.",
                        "positive" if up else "warning", {"yoy_pct": rg["yoy"]},
                        {"type": "values", "current": rg["current"], "last_year": rg.get("same_month_last_year")},
                        "Year-over-year comparison removes seasonality – use it to judge underlying momentum.", dataset))
    mg = g.get("margin_pct") or {}
    if mg.get("current") is not None and mg.get("previous") is not None:
        diff = mg["current"] - mg["previous"]
        if abs(diff) >= 1.0:
            out.append(_ins("profitability", f"Gross margin {'improved' if diff > 0 else 'fell'} by {abs(diff):.1f} percentage points",
                            f"Gross margin moved from {mg['previous']:.1f}% to {mg['current']:.1f}% in {mg['period']}.",
                            "positive" if diff > 0 else ("critical" if diff <= -3 else "warning"),
                            {"margin_now": mg["current"], "margin_prev": mg["previous"], "change_pp": round(diff, 2)},
                            {"type": "series", "metric": "margin_pct", "data": sales.get("monthly", [])[-13:]},
                            "Review discounting, product mix and unit costs for the period." if diff < 0
                            else "Identify which products or pricing changes drove the improvement.", dataset))
    if sales.get("top_products"):
        tp = sales["top_products"][0]
        out.append(_ins("products", f"{tp['name']} is the top revenue product ({tp.get('share_pct', 0):.1f}% of revenue)",
                        f"{tp['name']} generated {_fmt(tp.get('revenue'))} in revenue"
                        + (f" at a {tp['margin_pct']:.1f}% margin." if tp.get("margin_pct") is not None else "."),
                        "info", {"revenue": tp.get("revenue"), "share_pct": tp.get("share_pct")},
                        {"type": "table", "rows": sales["top_products"][:5]},
                        "Protect supply and pricing for top products; check dependence risk.", dataset))
    prods = sales.get("products") or []
    if len(prods) >= 5:
        weak = [p for p in prods if (p.get("margin_pct") is not None and p["margin_pct"] < 5) or (p.get("share_pct") or 0) < 0.5]
        if weak:
            out.append(_ins("products", f"{len(weak)} product(s) are low-performing",
                            "Products with under 0.5% of revenue or a gross margin below 5%: "
                            + ", ".join(p["name"] for p in weak[:6]) + ("…" if len(weak) > 6 else "") + ".",
                            "warning", {"count": len(weak)}, {"type": "table", "rows": weak[:10]},
                            "Evaluate pricing, promotion or discontinuation for these products.", dataset))
    conc = sales.get("concentration")
    if conc and conc.get("top10_share_pct") is not None:
        share = conc["top10_share_pct"]
        sev = "warning" if share >= 30 else "info"
        out.append(_ins("customers", f"Top 10 customers generate {share:.1f}% of revenue",
                        f"Across {conc['customers']:,} customers, the top 20% contribute {conc['top20pct_share_pct']:.1f}% of revenue.",
                        sev, conc, {"type": "table", "rows": sales.get("top_customers", [])[:10]},
                        "High concentration increases risk if a key account churns; review account health." if sev == "warning"
                        else "Revenue is reasonably diversified across customers.", dataset))
    regions = sales.get("regions") or []
    if len(regions) >= 2:
        best, worst = regions[0], regions[-1]
        out.append(_ins("regions", f"{worst['name']} is the weakest region by revenue",
                        f"{worst['name']} contributes {worst.get('share_pct', 0):.1f}% of revenue vs {best.get('share_pct', 0):.1f}% for {best['name']}.",
                        "info", {"best": best["name"], "worst": worst["name"]}, {"type": "table", "rows": regions},
                        "Compare headcount, pricing and channel mix by region.", dataset))
    return out


def regional_trend_insights(df: pd.DataFrame, roles: dict, dataset: dict | None = None) -> list[dict]:
    """Recent 3 complete months vs previous 3 per region."""
    rev, date, region = roles.get("revenue"), roles.get("date"), roles.get("region")
    if not (rev and date and region):
        return []
    t = pd.to_datetime(df[date], errors="coerce")
    m = t.dt.to_period("M")
    last = m.max()
    if t.max().day < 25:
        last = last - 1
    recent = (m > last - 3) & (m <= last)
    prior = (m > last - 6) & (m <= last - 3)
    v = pd.to_numeric(df[rev], errors="coerce")
    r = v[recent].groupby(df.loc[recent, region].astype(str)).sum()
    p = v[prior].groupby(df.loc[prior, region].astype(str)).sum()
    rows = []
    for k in r.index.union(p.index):
        a, b = float(r.get(k, 0)), float(p.get(k, 0))
        rows.append({"region": k, "recent_3m": round(a, 2), "prior_3m": round(b, 2), "change_pct": round((a - b) / b * 100, 2) if b else None})
    rows = [x for x in rows if x["change_pct"] is not None]
    if len(rows) < 2:
        return []
    rows.sort(key=lambda x: x["change_pct"])
    avg = float(np.mean([x["change_pct"] for x in rows]))
    w = rows[0]
    if w["change_pct"] < avg - 5:
        # Guard against a misleading comparison: one unusually large month in the prior window
        # (e.g. a few bulk orders) makes any normal quarter look like a collapse.
        sel = prior & (df[region].astype(str) == w["region"])
        pm = v[sel].groupby(m[sel]).sum()
        if len(pm) >= 3:
            top, rest = pm.max(), pm.drop(pm.idxmax())
            if rest.median() > 0 and top > 2 * rest.median():
                return [_ins("regions", f"{w['region']}: revenue {w['change_pct']:+.1f}% vs a spike-inflated prior period",
                             f"Revenue in {w['region']} changed {w['change_pct']:+.1f}% in the last three complete months vs the prior three, "
                             f"but the prior period includes an unusually high month ({pm.idxmax()}: {top:,.0f} vs a typical {rest.median():,.0f}). "
                             f"The decline mostly reflects that one-off month rather than a sustained drop.",
                             "info", {"region": w["region"], "change_pct": w["change_pct"], "spike_month": str(pm.idxmax()),
                                      "spike_value": round(float(top), 2), "typical_month": round(float(rest.median()), 2)},
                             {"type": "table", "rows": rows}, f"Check the orders behind {w['region']} in {pm.idxmax()} (see Anomaly Detection).", dataset)]
        return [_ins("regions", f"{w['region']} is lagging other regions ({w['change_pct']:+.1f}% over 3 months)",
                     f"Revenue in {w['region']} changed {w['change_pct']:+.1f}% in the last three complete months vs the prior three, "
                     f"compared with an average of {avg:+.1f}% across regions.",
                     "warning", {"region": w["region"], "change_pct": w["change_pct"], "average_pct": round(avg, 2)},
                     {"type": "table", "rows": rows}, f"Investigate customer churn, pricing and pipeline in {w['region']}.", dataset)]
    return []


def seasonality_insight(monthly: list[dict], dataset: dict | None = None) -> list[dict]:
    if len(monthly) < 24:
        return []
    s = pd.Series({pd.Timestamp(r["period"] + "-01"): r.get("revenue") for r in monthly}).dropna()
    if len(s) < 24:
        return []
    detrended = s / s.rolling(12, center=True, min_periods=6).mean()
    idx = detrended.groupby(detrended.index.month).mean()
    peak, low = idx.idxmax(), idx.idxmin()
    if idx[peak] < 1.08:
        return []
    names = {i: pd.Timestamp(2000, i, 1).strftime("%B") for i in range(1, 13)}
    return [_ins("seasonality", f"Seasonal peak in {names[peak]}, trough in {names[low]}",
                 f"After removing trend, {names[peak]} revenue runs {100 * (idx[peak] - 1):.0f}% above an average month and "
                 f"{names[low]} {100 * (1 - idx[low]):.0f}% below.",
                 "info", {"peak_month": names[peak], "peak_index": round(float(idx[peak]), 3), "low_month": names[low],
                          "low_index": round(float(idx[low]), 3)},
                 {"type": "seasonal_index", "data": [{"month": names[m], "index": round(float(v), 3)} for m, v in idx.items()]},
                 "Plan inventory, staffing and campaigns around the seasonal pattern.", dataset)]


def expense_insights(exp: dict, dataset: dict | None = None) -> list[dict]:
    out = []
    eg = (exp.get("growth") or {}).get("expenses") or {}
    if eg.get("mom") is not None and abs(eg["mom"]) >= 8:
        up = eg["mom"] > 0
        out.append(_ins("expenses", f"Expenses {'rose' if up else 'fell'} {abs(eg['mom']):.1f}% month-over-month",
                        f"Expenses in {eg['period']} were {_fmt(eg['current'])} vs {_fmt(eg['previous'])}.",
                        "warning" if up else "positive", {"mom_pct": eg["mom"], "current": eg["current"]},
                        {"type": "series", "metric": "expenses", "data": exp.get("monthly", [])[-13:]},
                        "Break the change down by department and category.", dataset))
    for u in (exp.get("unusual_increases") or [])[:3]:
        out.append(_ins("expenses", f"Unusual increase: {u['value']} ({u['change_pct']:+.0f}%)",
                        f"{u['dimension']} '{u['value']}' spent {_fmt(u['current'])} in {u['period']} vs a 6-month average of "
                        f"{_fmt(u['baseline_avg'])} (+{_fmt(u['increase'])}).",
                        "critical" if u["change_pct"] >= 60 else "warning", u, {"type": "values", **u},
                        f"Review the individual {u['value']} transactions for {u['period']}.", dataset))
    if exp.get("departments"):
        d = exp["departments"][0]
        out.append(_ins("expenses", f"{d['name']} is the largest cost centre ({d['share_pct']:.1f}% of expenses)",
                        f"{d['name']} accounts for {_fmt(d['amount'])} of total expenses.", "info", d,
                        {"type": "table", "rows": exp["departments"]}, "Benchmark the largest cost centres against revenue growth.", dataset))
    if exp.get("categories"):
        c = exp["categories"][0]
        out.append(_ins("expenses", f"{c['name']} is the largest expense category ({c['share_pct']:.1f}% of spend)",
                        f"{c['name']} accounts for {_fmt(c['amount'])} of total spend across {len(exp['categories'])} categories.",
                        "info", c, {"type": "table", "rows": exp["categories"][:10]},
                        f"Review what is booked under '{c['name']}' – broad buckets such as 'Other' often hide reclassifiable spend.", dataset))
    vc = exp.get("vendor_concentration") or {}
    if exp.get("vendors") and vc.get("top1_share_pct") is not None:
        v = exp["vendors"][0]
        high = vc["top1_share_pct"] >= 25
        out.append(_ins("vendors", f"Vendor concentration: {v['name']} receives {vc['top1_share_pct']:.1f}% of spend",
                        f"{v['name']} was paid {_fmt(v['amount'])} over {v['transactions']} transaction(s). The top 5 of "
                        f"{vc['vendors']} vendors receive {vc['top5_share_pct']:.1f}% of total spend.",
                        "warning" if high else "info", {**vc, "top_vendor": v["name"]}, {"type": "table", "rows": exp["vendors"][:10]},
                        "Check contract terms and supplier dependency for the largest vendors." if high
                        else "Compare prices of the largest vendors against alternatives.", dataset))
    big = (exp.get("largest_transactions") or [None])[0]
    if big and (big.get("share_pct") or 0) >= 5:
        label = next((str(v) for k, v in big.items() if k not in ("amount", "share_pct") and isinstance(v, str) and not v[:4].isdigit()), "One transaction")
        out.append(_ins("expenses", f"A single transaction is {big['share_pct']:.1f}% of all spend",
                        f"The largest transaction ({label}) is {_fmt(big['amount'])}. Large one-off items distort averages and trends.",
                        "info", {"amount": big["amount"], "share_pct": big["share_pct"]}, {"type": "table", "rows": exp["largest_transactions"]},
                        "Confirm the largest transactions are correctly classified and approved.", dataset))
    months = len(exp.get("monthly") or [])
    if exp.get("available") and months <= 1:
        out.append(_ins("data", "Only one month of data – trends and forecasts are not available",
                        "All transactions fall in a single month, so month-over-month growth, anomaly baselines and forecasts "
                        "cannot be calculated." if months else "No usable date column was found, so time-based analysis is not available.",
                        "info", {"months": months}, None, "Upload several months (ideally 12+) of the same register.", dataset))
    return out


def correlation_insights(df: pd.DataFrame, dataset: dict | None = None, threshold: float = 0.7) -> list[dict]:
    c = correlation(df, min_abs=threshold)
    out = []
    for p in c["pairs"][:3]:
        out.append(_ins("correlation", f"Strong {'positive' if p['r'] > 0 else 'negative'} correlation: {p['a']} & {p['b']} (r = {p['r']:.2f})",
                        f"Pearson correlation between {p['a']} and {p['b']} is {p['r']:.2f}. Correlation does not imply causation.",
                        "info", p, {"type": "pair", **p},
                        "Check whether the relationship is structural (e.g. cost scales with sales) or worth exploiting.", dataset))
    return out


def net_profit_insight(np_: dict) -> list[dict]:
    if not np_ or not np_.get("available"):
        return []
    g = np_.get("net_profit_growth") or {}
    out = []
    if g.get("mom") is not None and g["mom"] < -5:
        last = np_["monthly"][-1]
        prev = np_["monthly"][-2] if len(np_["monthly"]) > 1 else None
        out.append(_ins("profitability", f"Net operating profit fell {abs(g['mom']):.1f}% month-over-month",
                        f"Net profit in {last['period']} was {_fmt(last['net_profit'])}"
                        + (f" vs {_fmt(prev['net_profit'])} the month before." if prev else "."),
                        "critical" if g["mom"] < -20 else "warning", {"mom_pct": g["mom"]},
                        {"type": "table", "rows": np_["monthly"][-6:]},
                        "Compare gross profit and operating expense changes to find the main driver.", None))
    return out


def rank(insights: list[dict]) -> list[dict]:
    order = {"critical": 0, "warning": 1, "positive": 2, "info": 3}
    return sorted(insights, key=lambda i: order.get(i["severity"], 9))
