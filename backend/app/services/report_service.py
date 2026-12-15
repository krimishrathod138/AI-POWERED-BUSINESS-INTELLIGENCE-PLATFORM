"""Executive report generation (PDF / Excel / CSV). Sections are included only when data supports them.

Tables keep raw values plus a per-column kind ("text", "num", "dec", "int", "pct", "score"); each writer formats
them for its medium: the PDF right-aligns formatted figures, Excel stores real numbers with number formats, CSV
writes plain numbers. Every number is calculated from the referenced datasets at generation time.
"""
from __future__ import annotations

import csv
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import service as ai_service
from app.ml import forecasting
from app.models import AnomalyResult, Dataset, GeneratedReport, User, Workspace
from app.services import audit_service, dataset_service, insights_service
from app.utils import storage

ALL_SECTIONS = ["executive_summary", "business_performance", "revenue", "expenses", "profitability", "products",
                "regions", "customers", "anomalies", "forecasts", "risks", "investigations"]


def _f(v, pct=False, dp=0):
    """Format a number for running text."""
    if v is None:
        return "n/a"
    return f"{v:,.1f}%" if pct else f"{v:,.{dp}f}"


def _compact(v) -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{v / div:,.1f}{suf}"
    return f"{v:,.0f}"


def fmt_cell(v, kind: str) -> str:
    """Format one table value for display (PDF)."""
    if v is None or v == "":
        return "—"
    if kind == "text" or not isinstance(v, (int, float)):
        return str(v)
    if kind == "pct":
        return f"{v:,.1f}%"
    if kind == "dec":
        return f"{v:,.2f}"
    if kind == "score":
        return f"{v:.2f}"
    return f"{v:,.0f}"


def _table(title: str, columns: list[str], rows: list[list], kinds: list[str] | None = None, style: str = "table") -> dict:
    return {"title": title, "columns": columns, "rows": rows, "kinds": kinds or ["text"] * len(columns), "style": style}


def _plain_explanation(text: str) -> str:
    """Anomaly explanations without the statistician's notation: keep value and the 'N× the median' comparison."""
    return re.sub(r",?\s*robust z = [+-]?[\d.,]+", "", text or "").replace(" = ", " ").strip()


def build(db: Session, workspace_id: str, requested: list[str] | None) -> dict:
    res = insights_service.workspace_insights(db, workspace_id)
    ov, insights = res["overview"], res["insights"]
    want = set(requested or ALL_SECTIONS)
    sales, exp, np_, cust = ov.get("sales"), ov.get("expenses"), ov.get("net_profit") or {}, ov.get("customers") or {}
    sales_ds, exp_ds = ov.get("sales_dataset"), ov.get("expense_dataset")
    secs: list[dict] = []

    def src(*dss):
        parts = [f"{d['name']} v{d['version']} ({d['rows']:,} rows)" for d in dss if d]
        return "Source: " + "; ".join(parts) if parts else ""

    def add(key, title, paragraphs=None, tables=None, chart=None, source=""):
        if key in want:
            # Number sections consecutively: skipped sections (no supporting data) must not leave gaps.
            bare = re.sub(r"^\d+\.\s*", "", title)
            secs.append({"key": key, "title": f"{len(secs) + 1}. {bare}", "paragraphs": [p for p in (paragraphs or []) if p],
                         "tables": [t for t in (tables or []) if t["rows"]], "chart": chart, "source": source})

    # ---- headline figures for the cover
    kpis: list[dict] = []
    period = ""
    if sales:
        t, g = sales["totals"], (sales.get("growth") or {}).get("revenue") or {}
        dr = sales.get("date_range") or {}
        period = f"{dr['start'][:10]} to {dr['end'][:10]}" if dr.get("start") and dr.get("end") else ""
        kpis.append({"label": "Revenue", "value": _compact(t["revenue"]),
                     "sub": f"{_f(g.get('mom'), True)} vs previous month" if g.get("mom") is not None else "Total for the period"})
        if t.get("gross_margin_pct") is not None:
            kpis.append({"label": "Gross margin", "value": _f(t["gross_margin_pct"], True), "sub": f"Gross profit {_compact(t['gross_profit'])}"})
        if np_.get("available"):
            kpis.append({"label": "Net operating profit", "value": _compact(np_["net_profit"]), "sub": f"{_f(np_['net_margin_pct'], True)} net margin"})
        kpis.append({"label": "Orders", "value": f"{t['orders']:,}", "sub": f"Average order {_f(t['aov'], dp=2)}"})
    if exp and exp.get("available"):
        tot, eg = exp["totals"], (exp.get("growth") or {}).get("expenses") or {}
        if not period and exp.get("monthly"):
            period = f"{exp['monthly'][0]['period']} to {exp['monthly'][-1]['period']}"
        kpis.append({"label": "Operating expenses" if sales else "Total spend", "value": _compact(tot["expenses"]),
                     "sub": f"{_f(eg.get('mom'), True)} vs previous month" if eg.get("mom") is not None else f"{tot['records']:,} transactions"})
        if not sales:
            kpis.append({"label": "Transactions", "value": f"{tot['records']:,}", "sub": f"Average {_f(tot['average'], dp=2)}"})
            if exp.get("vendor_concentration"):
                vc = exp["vendor_concentration"]
                kpis.append({"label": "Vendors", "value": f"{vc['vendors']:,}", "sub": f"Top 5 receive {_f(vc['top5_share_pct'], True)}"})
            if exp.get("categories"):
                kpis.append({"label": "Largest category", "value": _f(exp["categories"][0]["share_pct"], True), "sub": exp["categories"][0]["name"]})
    kpis = kpis[:4]

    # ---- 1. Executive summary
    summ = ai_service.executive_summary(db, workspace_id, insights, ov)
    add("executive_summary", "Executive Summary",
        [summ.get("ai_narrative") or summ.get("summary", "")] + (["Narrative written by the local AI model from the verified facts listed below."] if summ["engine"] == "llm" else []),
        [_table("Key facts", ["Fact"], [[f] for f in summ["facts"]], style="list")], source=src(sales_ds, exp_ds))

    # ---- sales sections
    if sales:
        t, g = sales["totals"], (sales.get("growth") or {}).get("revenue") or {}
        rows = [["Revenue", t["revenue"]], ["Cost of sales", t["cost"]], ["Gross profit", t["gross_profit"]],
                ["Gross margin", t["gross_margin_pct"]], ["Orders", t["orders"]], ["Average order value", t["aov"]]]
        kinds_by_row = ["num", "num", "num", "pct", "int", "dec"]
        if np_.get("available"):
            rows += [["Operating expenses (overlapping months)", np_["operating_expenses"]], ["Net operating profit", np_["net_profit"]],
                     ["Net margin", np_["net_margin_pct"]]]
            kinds_by_row += ["num", "num", "pct"]
        # Mixed units in one column: pre-format so each row keeps its own unit.
        kpi_rows = [[r[0], fmt_cell(r[1], k)] for r, k in zip(rows, kinds_by_row)]
        add("business_performance", "Business Performance", [f"Data period: {period}." if period else ""],
            [_table("Headline KPIs", ["Metric", "Value"], kpi_rows, ["text", "fig"])], source=src(sales_ds, exp_ds if np_.get("available") else None))
        monthly = sales.get("monthly", [])
        add("revenue", "Revenue Analysis",
            [f"Latest complete month {g.get('period')}: revenue {_f(g.get('current'))}, {_f(g.get('mom'), True)} month on month, "
             f"{_f(g.get('yoy'), True)} year on year." if g.get("period") else "Insufficient monthly history for growth rates.",
             "The final month is incomplete and is excluded from growth calculations." if sales.get("partial_month_excluded") else ""],
            [_table("Monthly revenue (last 12 months)", ["Month", "Revenue", "Cost", "Gross profit", "Margin"],
                    [[m["period"], m.get("revenue"), m.get("cost"), m.get("profit"), m.get("margin_pct")] for m in monthly[-12:]],
                    ["text", "num", "num", "num", "pct"])],
            {"type": "line", "labels": [m["period"] for m in monthly[-24:]], "values": [m.get("revenue") or 0 for m in monthly[-24:]],
             "title": "Monthly revenue, last 24 months"}, source=src(sales_ds))

    # ---- expenses
    if exp and exp.get("available"):
        eg = (exp.get("growth") or {}).get("expenses") or {}
        tot = exp["totals"]
        tables = []
        for key, label in (("departments", "Department"), ("categories", "Category")):
            if exp.get(key):
                tables.append(_table(f"Spend by {label.lower()}", [label, "Amount", "Share"],
                                     [[d["name"], d["amount"], d["share_pct"]] for d in exp[key][:15]], ["text", "num", "pct"]))
        if exp.get("vendors"):
            tables.append(_table("Top vendors", ["Vendor", "Amount", "Transactions", "Share"],
                                 [[v["name"], v["amount"], v["transactions"], v["share_pct"]] for v in exp["vendors"][:15]], ["text", "num", "int", "pct"]))
        monthly = exp.get("monthly") or []
        if len(monthly) > 1:
            tables.append(_table("Spend by month (last 12)", ["Month", "Amount"], [[m["period"], m["expenses"]] for m in monthly[-12:]], ["text", "num"]))
        if exp.get("unusual_increases"):
            tables.append(_table("Unusual increases against the 6-month average", ["Item", "Period", "Current", "Baseline", "Change"],
                                 [[u["value"], u["period"], u["current"], u["baseline_avg"], u["change_pct"]] for u in exp["unusual_increases"][:8]],
                                 ["text", "text", "num", "num", "pct"]))
        if exp.get("largest_transactions") and not sales:
            lt = exp["largest_transactions"][:10]
            cols = [c for c in lt[0] if c != "share_pct"]
            tables.append(_table("Largest transactions", [c.replace("_", " ").title() if c == "amount" else c for c in cols],
                                 [[r[c] for c in cols] for r in lt], ["num" if c == "amount" else "text" for c in cols]))
        paras = [f"Total {'expenses' if sales else 'spend'} {_f(tot['expenses'])} across {_f(tot['records'])} transactions "
                 f"(average {_f(tot['average'], dp=2)})" + (f" with {_f(tot['vendors'])} vendors." if tot.get("vendors") else "."),
                 f"Latest complete month {eg['period']}: {_f(eg.get('mom'), True)} month on month." if eg.get("mom") is not None
                 else "Not enough complete months to calculate month-on-month growth.",
                 "The final month is incomplete and is excluded from growth calculations." if exp.get("partial_month_excluded") else ""]
        chart = ({"type": "line", "labels": [m["period"] for m in monthly[-24:]], "values": [m["expenses"] or 0 for m in monthly[-24:]],
                  "title": "Monthly spend, last 24 months"} if len(monthly) > 1 else None)
        add("expenses", "Expense Analysis", paras, tables, chart, source=src(exp_ds))

    # ---- profitability
    if sales and sales["totals"].get("gross_profit") is not None:
        mg = (sales.get("growth") or {}).get("margin_pct") or {}
        paras = [f"Gross profit {_f(sales['totals']['gross_profit'])} at a {_f(sales['totals']['gross_margin_pct'], True)} gross margin "
                 f"(gross profit = revenue − cost of sales)."]
        if mg.get("current") is not None:
            paras.append(f"Margin in {mg['period']}: {_f(mg['current'], True)} against {_f(mg['previous'], True)} the previous month.")
        tables = []
        if np_.get("available"):
            paras.append(f"Net operating profit = {np_['definition']}.")
            tables.append(_table("Net operating profit by month (last 12)", ["Month", "Gross profit", "Opex", "Net profit", "Net margin"],
                                 [[m["period"], m["gross_profit"], m["operating_expenses"], m["net_profit"], m["net_margin_pct"]] for m in np_["monthly"][-12:]],
                                 ["text", "num", "num", "num", "pct"]))
        else:
            paras.append("Net profit not computed: " + np_.get("reason", "insufficient data."))
        add("profitability", "Profitability", paras, tables, source=src(sales_ds, exp_ds if np_.get("available") else None))

    if sales and sales.get("products"):
        cols, kinds = ["Product", "Revenue", "Share", "Margin"], ["text", "num", "pct", "pct"]
        rowf = lambda p: [p["name"], p.get("revenue"), p.get("share_pct"), p.get("margin_pct")]  # noqa: E731
        add("products", "Product Analysis", [f"{len(sales['products'])} products sold in the period."],
            [_table("Top 10 products by revenue", cols, [rowf(p) for p in sales["top_products"]], kinds),
             _table("Lowest 10 products by revenue", cols, [rowf(p) for p in sales["low_products"]], kinds)], source=src(sales_ds))
    if sales and sales.get("regions"):
        regs = sales["regions"]
        add("regions", "Regional Analysis", [f"{regs[0]['name']} is the largest region at {_f(regs[0].get('share_pct'), True)} of revenue."],
            [_table("Revenue by region", ["Region", "Revenue", "Share", "Margin"],
                    [[r["name"], r.get("revenue"), r.get("share_pct"), r.get("margin_pct")] for r in regs], ["text", "num", "pct", "pct"])],
            {"type": "bar", "labels": [r["name"] for r in regs], "values": [r.get("revenue") or 0 for r in regs], "title": "Revenue by region"},
            source=src(sales_ds))
    if cust.get("available") and sales:
        paras = [f"{cust['total_customers']:,} customers; repeat customer rate {_f(cust.get('repeat_customer_rate_pct'), True)}."]
        if cust.get("clv"):
            paras.append(f"Average historical customer lifetime value {_f(cust['clv']['average'], dp=2)} ({cust['clv']['method']}).")
        tables = [_table("Top customers by revenue", ["Customer", "Revenue", "Share"],
                         [[c["name"], c["revenue"], c["share_pct"]] for c in sales.get("top_customers", [])], ["text", "num", "pct"])]
        if cust.get("rfm_segments"):
            tables.append(_table("RFM segments", ["Segment", "Customers", "Revenue share"],
                                 [[s["segment"], s["customers"], s["revenue_share_pct"]] for s in cust["rfm_segments"]], ["text", "int", "pct"]))
        add("customers", "Customer Analysis", paras, tables, source=src(sales_ds))

    # ---- anomalies
    an = db.scalar(select(AnomalyResult).where(AnomalyResult.workspace_id == workspace_id).order_by(AnomalyResult.created_at.desc()))
    if an:
        rows = []
        for k, a in enumerate(an.anomalies[:10], 1):
            rec = a.get("record") or {}
            ctx = [f"{c}: {str(v)[:10] if re.match(r'^\d{4}-\d{2}-\d{2}', str(v)) else v}" for c, v in rec.items() if isinstance(v, str) and v][:2]
            rows.append([k, " · ".join(ctx) or (f"Row {a['row']}" if "row" in a else "—"), str(a.get("severity", "")).title(),
                         _plain_explanation(a.get("explanation", ""))])
        add("anomalies", "Anomalies",
            [f"The latest run flagged {an.anomaly_count:,} of {an.total_records:,} records ({100 * an.anomaly_count / max(an.total_records, 1):.1f}%). "
             "The ten most unusual are listed with the values that made them stand out.", an.summary.get("note", "")],
            [_table("Most unusual records", ["#", "Record", "Severity", "Why it stands out"], rows, ["int", "text", "text", "text"])])

    # ---- forecasts
    fc_src = (sales_ds, "revenue", "Revenue") if sales and sales_ds else \
             (exp_ds, "expense", "Spend") if exp and exp.get("available") and exp_ds else (None, None, None)
    if fc_src[0]:
        ds, _, df = dataset_service.ready_dataset(db, workspace_id, fc_src[0]["id"])
        roles = {k: v for k, v in (ds.metric_config or {}).items() if not k.startswith("_")}
        target = roles.get(fc_src[1]) or (roles.get("cost") if fc_src[1] == "expense" else None)
        if roles.get("date") and target:
            fc = forecasting.forecast(df, roles["date"], target, "month", 6)
            if fc["status"] == "ok":
                hist = (fc.get("history") or [])[-18:]
                chart = {"type": "forecast", "title": f"{fc_src[2]}: actual and forecast (estimate)",
                         "labels": [h["period"][:7] for h in hist] + [f["period"][:7] for f in fc["forecast"]],
                         "actual": [h["actual"] for h in hist],
                         "forecast": [f["value"] for f in fc["forecast"]], "lower": [f["lower"] for f in fc["forecast"]],
                         "upper": [f["upper"] for f in fc["forecast"]]} if hist else None
                add("forecasts", "Forecasts (estimates)",
                    [f"Best model on a chronological holdout: {fc['best_model_label']} (MAE {_f(fc['metrics']['mae'])}, "
                     f"RMSE {_f(fc['metrics']['rmse'])}, MAPE {_f(fc['metrics']['mape'], True)}).", fc["disclaimer"]],
                    [_table(f"{fc_src[2]} forecast, next 6 months", ["Month", "Estimate", "Lower", "Upper"],
                            [[f["period"][:7], f["value"], f["lower"], f["upper"]] for f in fc["forecast"]], ["text", "num", "num", "num"])],
                    chart, source=src(fc_src[0]))
            else:
                add("forecasts", "Forecasts", [fc.get("message", "Forecast not available.")], source=src(fc_src[0]))

    risky = [i for i in insights if i["severity"] in ("critical", "warning")]
    if risky:
        add("risks", "Business Risks", [f"{len(risky)} finding(s) from the data that deserve attention, most severe first."],
            [_table("Risks identified from the data", ["Severity", "Finding", "Detail"],
                    [[i["severity"].title(), i["title"], i["explanation"]] for i in risky[:10]])])
    if insights:
        add("investigations", "Suggested Investigations", [],
            [_table("Next steps", ["Finding", "Suggested investigation"], [[i["title"], i["suggested_investigation"]] for i in insights[:10]])])
    datasets = [d for d in (sales_ds, exp_ds) if d]
    return {"sections": secs, "datasets": datasets, "kpis": kpis, "period": period, "skipped": ov.get("skipped_datasets") or []}


# ---------------------------------------------------------------- writers
INK, RAIL, MUTED, LINE, NOTE = "#18211C", "#0E3B2E", "#535C56", "#D3D8CF", "#B4441C"
SERIES, FORECAST, PAPER = "#1F8A63", "#2F75D6", "#F4F5F1"
WIDE_TEXT = {"Why it stands out", "Detail", "Suggested investigation", "Fact", "Finding", "Explanation"}
SHORT_TEXT = {"Severity", "Month", "Period", "Segment", "Region"}


def _pdf(path: Path, title: str, ws_name: str, data: dict, generated: str) -> None:
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.charts.linecharts import HorizontalLineChart
    from reportlab.graphics.shapes import Drawing, Line, String
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph,
                                    Spacer, Table, TableStyle)
    from reportlab.platypus.flowables import HRFlowable
    from reportlab.platypus.tableofcontents import TableOfContents

    C = colors.HexColor
    ink, rail, muted, line, note = C(INK), C(RAIL), C(MUTED), C(LINE), C(NOTE)
    W, H = A4
    margin = 18 * mm
    avail = W - 2 * margin

    def st(name, **kw):
        base = {"fontName": "Helvetica", "fontSize": 9.5, "leading": 13.5, "textColor": ink}
        base.update(kw)
        return ParagraphStyle(name, **base)

    body = st("body", spaceAfter=4)
    h1 = st("H1", fontName="Helvetica-Bold", fontSize=16, leading=20, spaceBefore=4, spaceAfter=0, keepWithNext=1)
    h3 = st("h3", fontName="Helvetica-Bold", fontSize=9.5, leading=12, spaceBefore=8, spaceAfter=4, keepWithNext=1)
    cap = st("cap", fontName="Helvetica-Bold", fontSize=6.8, leading=8.5, textColor=muted)
    cap_r = ParagraphStyle("capr", parent=cap, alignment=TA_RIGHT)
    cell = st("cell", fontSize=8.2, leading=10.5)
    cell_r = ParagraphStyle("cellr", parent=cell, alignment=TA_RIGHT)
    small = st("small", fontSize=7.5, leading=10, textColor=muted)
    bullet = st("bullet", fontSize=9, leading=12.5, leftIndent=9, bulletIndent=0, spaceAfter=2)

    def esc(t):
        return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("**", "")

    class Doc(BaseDocTemplate):
        def afterFlowable(self, f):
            if isinstance(f, Paragraph) and f.style.name == "H1":
                text = f.getPlainText()
                key = "h-" + re.sub(r"\W+", "-", text)
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, 0, 0)
                self.notify("TOCEntry", (0, text, self.page, key))

    def cover_page(c, doc):
        c.saveState()
        c.setFillColor(rail)
        c.rect(0, H - 62 * mm, W, 62 * mm, stroke=0, fill=1)
        for i, (x, h) in enumerate(((0, 6), (5, 10), (10, 14))):  # the InsightIQ bars mark
            c.setFillColor(colors.white if i == 2 else C("#A9C4B8"))
            c.rect(margin + x * mm / 1.6, H - 22 * mm, 2.6 * mm, h * mm / 1.6, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 13)
        c.drawString(margin + 12 * mm, H - 20.5 * mm, "InsightIQ")
        c.setFont("Helvetica", 8.5)
        c.setFillColor(C("#DCE8E1"))
        c.drawString(margin, H - 50 * mm, "Executive report · calculated from your own data")
        c.setFont("Helvetica", 7.5)
        c.setFillColor(muted)
        c.drawString(margin, 10 * mm, f"Generated {generated}")
        c.restoreState()

    def body_page(c, doc):
        c.saveState()
        c.setStrokeColor(line)
        c.setLineWidth(0.5)
        c.line(margin, H - 12 * mm, W - margin, H - 12 * mm)
        c.setFont("Helvetica-Bold", 7.5)
        c.setFillColor(ink)
        c.drawString(margin, H - 10 * mm, title[:90])
        c.setFont("Helvetica", 7.5)
        c.setFillColor(muted)
        c.drawRightString(W - margin, H - 10 * mm, f"{ws_name}{' · ' + data['period'] if data.get('period') else ''}"[:100])
        c.line(margin, 14 * mm, W - margin, 14 * mm)
        c.drawString(margin, 10 * mm, f"InsightIQ · generated {generated} · figures calculated from the referenced datasets; forecasts are estimates")
        c.drawRightString(W - margin, 10 * mm, f"Page {doc.page}")
        c.restoreState()

    doc = Doc(str(path), pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=18 * mm, bottomMargin=20 * mm,
              title=title, author="InsightIQ", subject=f"{ws_name} executive report")
    doc.addPageTemplates([
        PageTemplate("cover", [Frame(margin, 20 * mm, avail, H - 62 * mm - 32 * mm, id="cf", showBoundary=0)], onPage=cover_page),
        PageTemplate("body", [Frame(margin, 20 * mm, avail, H - 38 * mm, id="bf", showBoundary=0)], onPage=body_page),
    ])

    def kpi_strip(kpis):
        if not kpis:
            return []
        n = len(kpis)
        cells = [[Paragraph(esc(k["label"]).upper(), cap) for k in kpis],
                 [Paragraph(f"<font size=19><b>{esc(k['value'])}</b></font>", st("kv", fontSize=19, leading=23)) for k in kpis],
                 [Paragraph(esc(k["sub"]), small) for k in kpis]]
        t = Table(cells, colWidths=[avail / n] * n, hAlign="LEFT")
        t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.6, ink), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, 0), 6), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return [t]

    def table_flow(t):
        cols, kinds = t["columns"], t["kinds"]
        if t.get("style") == "list":
            return [CondPageBreak(30 * mm), Paragraph(esc(t["title"]), h3)] + [Paragraph(esc(r[0]), bullet, bulletText="•") for r in t["rows"]]
        num = [k not in ("text",) for k in kinds]
        weights = [0.45 if c == "#" else (1.0 if num[i] or c in SHORT_TEXT else (3.2 if c in WIDE_TEXT else 1.9))
                   for i, (c, k) in enumerate(zip(cols, kinds))]
        total = sum(weights)
        widths = [avail * w / total for w in weights]
        rows = [[Paragraph(esc(c).upper(), cap_r if num[i] else cap) for i, c in enumerate(cols)]]
        rows += [[Paragraph(esc(v if kinds[i] == "fig" else fmt_cell(v, kinds[i])), cell_r if num[i] else cell) for i, v in enumerate(r)]
                 for r in t["rows"]]
        tbl = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        tbl.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, 0), 0.9, ink),
            ("LINEBELOW", (0, 1), (-1, -1), 0.25, line),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
            ("LEFTPADDING", (1, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-2, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 3.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ]))
        head = Paragraph(esc(t["title"]), h3)
        # Small tables stay whole; longer ones may split (header repeats) once the title and a few rows fit.
        return [KeepTogether([head, tbl])] if len(t["rows"]) <= 8 else [CondPageBreak(40 * mm), head, tbl]

    def chart_flow(ch):
        hgt = 58 * mm
        d = Drawing(avail, hgt)
        d.add(String(0, hgt - 8, ch["title"], fontName="Helvetica-Bold", fontSize=8, fillColor=ink))
        labels = [str(x) for x in ch["labels"]]
        step = max(1, len(labels) // 9)
        names = [lab[2:] if len(lab) == 7 and lab[4] == "-" else lab for lab in labels]
        last_ok = (len(names) - 1) % step >= max(1, step * 0.6)
        names = [n if i % step == 0 or (i == len(names) - 1 and last_ok) else "" for i, n in enumerate(names)]
        if ch["type"] == "bar":
            c = VerticalBarChart()
            c.data = [[float(v) for v in ch["values"]]]
            c.bars[0].fillColor = C(SERIES)
            c.bars[0].strokeColor = None
            c.barSpacing = 2
            c.groupSpacing = 10
        else:
            c = HorizontalLineChart()
            if ch["type"] == "forecast":
                n_hist = len(ch["actual"])
                pad = [None] * (n_hist - 1)
                last = ch["actual"][-1]
                c.data = [ch["actual"] + [None] * len(ch["forecast"]), pad + [last] + ch["forecast"],
                          pad + [last] + ch["lower"], pad + [last] + ch["upper"]]
                c.lines[0].strokeColor, c.lines[0].strokeWidth = C(SERIES), 1.6
                c.lines[1].strokeColor, c.lines[1].strokeWidth, c.lines[1].strokeDashArray = C(FORECAST), 1.6, [4, 3]
                for k in (2, 3):
                    c.lines[k].strokeColor, c.lines[k].strokeWidth, c.lines[k].strokeDashArray = C("#9DB9E8"), 0.7, [1, 2]
                for k, (lab, col, dash) in enumerate((("Actual", SERIES, None), ("Forecast (estimate)", FORECAST, [4, 3]),
                                                      ("Interval", "#9DB9E8", [1, 2]))):
                    x0 = k * 42 * mm
                    ln = Line(x0, hgt - 18, x0 + 14, hgt - 18, strokeColor=C(col), strokeWidth=1.6)
                    if dash:
                        ln.strokeDashArray = dash
                    d.add(ln)
                    d.add(String(x0 + 17, hgt - 20.5, lab, fontName="Helvetica", fontSize=7, fillColor=muted))
            else:
                c.data = [[float(v) for v in ch["values"]]]
                c.lines[0].strokeColor, c.lines[0].strokeWidth = C(SERIES), 1.6
        c.x, c.y, c.width, c.height = 14 * mm, 8 * mm, avail - 16 * mm, hgt - (30 * mm if ch["type"] == "forecast" else 22 * mm)
        c.categoryAxis.categoryNames = names
        c.categoryAxis.labels.fontName = c.valueAxis.labels.fontName = "Helvetica"
        c.categoryAxis.labels.fontSize = c.valueAxis.labels.fontSize = 6.5
        c.categoryAxis.labels.fillColor = c.valueAxis.labels.fillColor = muted
        c.categoryAxis.strokeColor = C("#B9BFB5")
        c.categoryAxis.tickDown = 0
        c.valueAxis.strokeColor = None
        c.valueAxis.visibleGrid = 1
        c.valueAxis.gridStrokeColor = C("#E3E6DF")
        c.valueAxis.gridStrokeWidth = 0.4
        c.valueAxis.visibleTicks = 0
        c.valueAxis.labelTextFormat = _compact
        vals = [v for s in c.data for v in s if v is not None]
        if vals and min(vals) >= 0:
            c.valueAxis.valueMin = 0
        d.add(c)
        return d

    toc = TableOfContents()
    toc.levelStyles = [st("toc", fontSize=9, leading=15, textColor=ink)]
    toc.dotsMinLevel = 0

    ds_line = "; ".join(f"{esc(d['name'])} v{d['version']} ({d['rows']:,} rows)" for d in data["datasets"]) or "none"
    story = [Spacer(1, 8 * mm),
             Paragraph(esc(title), st("title", fontName="Helvetica-Bold", fontSize=28, leading=32)),
             Spacer(1, 3 * mm),
             Paragraph(f"{esc(ws_name)}{' · ' + esc(data['period']) if data.get('period') else ''}", st("sub", fontSize=11, leading=15, textColor=muted)),
             Spacer(1, 12 * mm), *kpi_strip(data.get("kpis") or []), Spacer(1, 10 * mm),
             Paragraph("CONTENTS", cap), HRFlowable(width="100%", thickness=0.9, color=ink, spaceBefore=3, spaceAfter=4), toc,
             Spacer(1, 6 * mm),
             Paragraph(f"<b>Datasets:</b> {ds_line}", small),
             *[Paragraph(f"<b>Not used:</b> {esc(sk['name'])} v{sk['version']} ({esc(sk['reason'])}, too little data for business figures).", small)
               for sk in data.get("skipped") or []],
             Paragraph("All figures are calculated from the referenced datasets at generation time. Forecasts are statistical estimates, "
                       "not guarantees. Anomalies are statistically unusual records, not proof of error or fraud.", small),
             NextPageTemplate("body"), PageBreak()]

    for s in data["sections"]:
        # Start a section on a new page only when little room is left; the heading keeps with what follows.
        story += [CondPageBreak(60 * mm), KeepTogether([Paragraph(esc(s["title"]), h1),
                                                         HRFlowable(width="100%", thickness=0.9, color=ink, spaceBefore=4, spaceAfter=7),
                                                         *[Paragraph(esc(p), body) for p in s["paragraphs"][:1]]])]
        story += [Paragraph(esc(p), body) for p in s["paragraphs"][1:]]
        if s.get("chart") and (s["chart"].get("values") or s["chart"].get("actual")):
            story += [Spacer(1, 2 * mm), chart_flow(s["chart"])]
        for t in s["tables"]:
            story += table_flow(t)
        if s.get("source"):
            story += [Spacer(1, 2 * mm), HRFlowable(width="100%", thickness=0.25, color=line, spaceAfter=2), Paragraph(esc(s["source"]), small)]
        story.append(Spacer(1, 9 * mm))
    doc.multiBuild(story)


def _xlsx(path: Path, title: str, ws_name: str, data: dict, generated: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    numfmt = {"num": "#,##0", "int": "#,##0", "dec": "#,##0.00", "pct": '0.0"%"', "score": "0.00"}
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=RAIL[1:])
    rule = Border(bottom=Side(style="thin", color=LINE[1:]))
    wb = Workbook()
    cover = wb.active
    cover.title = "Report"
    cover["A1"] = title
    cover["A1"].font = Font(bold=True, size=16, color=INK[1:])
    cover.append(["Workspace", ws_name])
    if data.get("period"):
        cover.append(["Period", data["period"]])
    cover.append(["Generated", generated])
    for d in data["datasets"]:
        cover.append(["Dataset", f"{d['name']} (v{d['version']}, {d['rows']:,} rows)"])
    for sk in data.get("skipped") or []:
        cover.append(["Not used", f"{sk['name']} (v{sk['version']}): {sk['reason']}, too little data for business figures"])
    if data.get("kpis"):
        cover.append([])
        cover.append(["Headline figures"])
        cover.cell(cover.max_row, 1).font = Font(bold=True, color=RAIL[1:])
        for k in data["kpis"]:
            cover.append([k["label"], k["value"], k["sub"]])
    cover.append([])
    cover.append(["Sections"])
    cover.cell(cover.max_row, 1).font = Font(bold=True, color=RAIL[1:])
    for s in data["sections"]:
        cover.append([s["title"]])
    cover.append([])
    cover.append(["Figures are calculated from the referenced datasets. Forecasts are statistical estimates."])
    cover.column_dimensions["A"].width = 34
    cover.column_dimensions["B"].width = 48
    cover.column_dimensions["C"].width = 36

    used = {"Report"}
    for s in data["sections"]:
        name = re.sub(r"[\[\]:*?/\\]", "-", s["title"].split(". ", 1)[-1])[:31]
        while name in used:
            name = name[:28] + f"_{len(used)}"
        used.add(name)
        sh = wb.create_sheet(name)
        sh.append([s["title"]])
        sh["A1"].font = Font(bold=True, size=13, color=INK[1:])
        for p in s["paragraphs"]:
            sh.append([str(p).replace("**", "")])
            sh.cell(sh.max_row, 1).alignment = Alignment(wrap_text=False)
        widths: dict[int, int] = {}
        for t in s["tables"]:
            sh.append([])
            sh.append([t["title"]])
            sh.cell(sh.max_row, 1).font = Font(bold=True, color=RAIL[1:])
            sh.append(t["columns"])
            for c in sh[sh.max_row]:
                c.font, c.fill = head_font, head_fill
            for r in t["rows"]:
                sh.append([v for v in r])
                for j, (v, kind) in enumerate(zip(r, t["kinds"]), 1):
                    c = sh.cell(sh.max_row, j)
                    c.border = rule
                    if isinstance(v, (int, float)) and kind in numfmt:
                        c.number_format = numfmt[kind]
                        c.alignment = Alignment(horizontal="right", vertical="top")
                    else:
                        c.alignment = Alignment(wrap_text=True, vertical="top")
                    widths[j] = max(widths.get(j, 10), min(60, len(fmt_cell(v, kind)) + 2))
            for j, c in enumerate(t["columns"], 1):
                widths[j] = max(widths.get(j, 10), len(str(c)) + 2)
        if s.get("source"):
            sh.append([])
            sh.append([s["source"]])
            sh.cell(sh.max_row, 1).font = Font(italic=True, color=MUTED[1:])
        for j, w in widths.items():
            sh.column_dimensions[get_column_letter(j)].width = w
        if not widths:
            sh.column_dimensions["A"].width = 100
    wb.save(path)


def _csv(path: Path, title: str, ws_name: str, data: dict, generated: str) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["report", title])
        w.writerow(["workspace", ws_name])
        w.writerow(["generated", generated])
        for d in data["datasets"]:
            w.writerow(["dataset", d["name"], f"v{d['version']}", d["rows"]])
        for s in data["sections"]:
            for p in s["paragraphs"]:
                w.writerow([s["title"], "text", str(p).replace("**", "")])
            for t in s["tables"]:
                w.writerow([s["title"], t["title"], *t["columns"]])
                for r in t["rows"]:
                    # Plain machine-readable numbers (no thousands separators); round floats sensibly.
                    w.writerow([s["title"], t["title"], *[round(v, 4) if isinstance(v, float) else ("" if v is None else v) for v in r]])


WRITERS = {"pdf": _pdf, "xlsx": _xlsx, "csv": _csv}
MEDIA = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv"}


def generate(db: Session, user: User, workspace_id: str, title: str, fmt: str, sections: list[str] | None) -> GeneratedReport:
    if fmt not in WRITERS:
        raise HTTPException(422, "format must be pdf, xlsx or csv")
    if not db.scalar(select(Dataset.id).where(Dataset.workspace_id == workspace_id, Dataset.status == "ready")):
        raise HTTPException(409, "Upload at least one dataset before generating a report")
    data = build(db, workspace_id, sections)
    ws = db.get(Workspace, workspace_id)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rid = str(uuid.uuid4())
    path = storage.reports_dir(workspace_id) / f"{rid}.{fmt}"
    WRITERS[fmt](path, title, ws.name, data, generated)
    rep = GeneratedReport(id=rid, workspace_id=workspace_id, title=title, format=fmt, dataset_ids=[d["id"] for d in data["datasets"]],
                          file_path=storage.relative(path), file_size=path.stat().st_size, sections=[s["key"] for s in data["sections"]],
                          created_by=user.id)
    db.add(rep)
    audit_service.record(db, "report.generated", user_id=user.id, workspace_id=workspace_id, entity_type="report", entity_id=rid,
                         details={"format": fmt, "title": title}, commit=False)
    db.commit()
    return rep
