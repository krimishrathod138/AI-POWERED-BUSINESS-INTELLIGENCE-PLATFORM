import pandas as pd
import pytest

from app.analytics import engine, kpis
from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset

SALES = pd.read_csv(SAMPLE_DIR / "Sales_Sample_3k.csv", parse_dates=["Order_Date"])
ROLES = {"revenue": "Sales", "cost": "Cost", "date": "Order_Date", "product": "Product", "region": "Region",
         "customer": "Customer_ID", "quantity": "Quantity", "order_id": "Order_ID", "category": "Category"}


def test_sales_kpis_match_independent_calculation():
    k = kpis.sales_kpis(SALES, ROLES)
    t = k["totals"]
    rev, cost = SALES["Sales"].sum(), SALES["Cost"].sum()
    assert t["revenue"] == pytest.approx(rev, abs=0.01)
    assert t["cost"] == pytest.approx(cost, abs=0.01)
    assert t["gross_profit"] == pytest.approx(rev - cost, abs=0.01)
    assert t["gross_margin_pct"] == pytest.approx((rev - cost) / rev * 100, abs=0.01)
    assert t["orders"] == SALES["Order_ID"].nunique()
    top = SALES.groupby("Product")["Sales"].sum().sort_values(ascending=False)
    assert k["top_products"][0]["name"] == top.index[0]
    assert k["top_products"][0]["revenue"] == pytest.approx(top.iloc[0], abs=0.01)
    m = SALES.groupby(SALES["Order_Date"].dt.to_period("M"))["Sales"].sum()
    g = k["growth"]["revenue"]
    assert g["mom"] == pytest.approx((m.iloc[-1] - m.iloc[-2]) / m.iloc[-2] * 100, abs=0.01)
    assert g["yoy"] == pytest.approx((m.iloc[-1] - m.iloc[-13]) / m.iloc[-13] * 100, abs=0.01)
    assert sum(r["share_pct"] for r in k["regions"]) == pytest.approx(100, abs=0.05)  # per-row 2dp rounding


def test_safe_math_edge_cases():
    assert engine.safe_div(1, 0) is None
    assert engine.safe_div(None, 5) is None
    assert engine.pct_change(10, 0) is None
    df = pd.DataFrame({"Date": pd.to_datetime(["2025-01-01", "2025-02-01"]), "Sales": [0.0, 0.0], "Cost": [None, 5.0]})
    k = kpis.sales_kpis(df, {"revenue": "Sales", "cost": "Cost", "date": "Date"})
    assert k["totals"]["gross_margin_pct"] is None  # no division by zero
    assert k["growth"]["revenue"]["mom"] is None


def test_partial_month_excluded_from_growth():
    df = pd.DataFrame({"Date": pd.to_datetime(["2025-01-10", "2025-02-10", "2025-03-03"]), "Sales": [100.0, 200.0, 5.0]})
    k = kpis.sales_kpis(df, {"revenue": "Sales", "date": "Date"})
    assert k["partial_month_excluded"] is True
    assert k["growth"]["revenue"]["mom"] == pytest.approx(100.0)


def test_aggregate_matches_pandas_and_filters():
    res = engine.aggregate(SALES, {"dimensions": ["Region"], "measures": [{"column": "Sales", "agg": "sum", "alias": "rev"}],
                                   "filters": [{"column": "Channel", "op": "eq", "value": "Online"}],
                                   "sort": {"by": "rev", "desc": True}})
    exp = SALES[SALES["Channel"] == "Online"].groupby("Region")["Sales"].sum().sort_values(ascending=False)
    assert [r["Region"] for r in res["rows"]] == list(exp.index)
    assert res["rows"][0]["rev"] == pytest.approx(exp.iloc[0], abs=0.01)
    res = engine.aggregate(SALES, {"date_dimension": {"column": "Order_Date", "grain": "quarter"},
                                   "measures": [{"column": "Sales", "agg": "avg"}, {"column": "*", "agg": "count"}],
                                   "date_range": {"column": "Order_Date", "start": "2025-01-01", "end": "2025-12-31"}})
    assert len(res["rows"]) == 4
    assert sum(r["count"] for r in res["rows"]) == ((SALES["Order_Date"] >= "2025-01-01") & (SALES["Order_Date"] <= "2025-12-31")).sum()


def test_aggregate_rejects_injection():
    with pytest.raises(engine.QueryError):
        engine.aggregate(SALES, {"dimensions": ['Region"; DROP TABLE data; --'], "measures": []})
    with pytest.raises(engine.QueryError):
        engine.aggregate(SALES, {"measures": [{"column": "Sales", "agg": "sum); DELETE FROM data; --"}]})
    # malicious *values* are bound parameters → simply match nothing
    res = engine.aggregate(SALES, {"dimensions": ["Region"], "measures": [{"column": "Sales", "agg": "sum"}],
                                   "filters": [{"column": "Region", "op": "eq", "value": "x' OR '1'='1"}]})
    assert res["rows"] == []
    with pytest.raises(engine.QueryError):
        engine.aggregate(SALES, {"measures": [{"column": "Region", "agg": "sum"}]})


def test_describe_and_correlation():
    d = engine.describe(SALES, "Sales")
    assert d["median"] == pytest.approx(SALES["Sales"].median(), abs=1e-4)
    assert d["variance"] == pytest.approx(SALES["Sales"].var(), rel=1e-6)
    c = engine.correlation(SALES)
    pair = next(p for p in c["pairs"] if {p["a"], p["b"]} == {"Sales", "Cost"})
    assert pair["r"] == pytest.approx(SALES["Sales"].corr(SALES["Cost"]), abs=1e-3)


def test_overview_with_net_profit_and_customers(client, user):
    ws = create_workspace(client, user)
    upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales")
    upload_dataset(client, user, ws, SAMPLE_DIR / "Expenses.xlsx", name="Expenses", sheet="Expenses")
    ov = client.get(f"/api/v1/workspaces/{ws}/analytics/overview", headers=user["headers"]).json()
    assert ov["sales"]["totals"]["revenue"] == pytest.approx(SALES["Sales"].sum(), abs=0.01)
    exp = pd.read_excel(SAMPLE_DIR / "Expenses.xlsx", sheet_name="Expenses")
    assert ov["expenses"]["totals"]["expenses"] == pytest.approx(exp["Amount"].sum(), abs=0.01)
    assert ov["expenses"]["departments"][0]["name"] == exp.groupby("Department")["Amount"].sum().idxmax()
    np_ = ov["net_profit"]
    assert np_["available"] is True
    assert np_["net_profit"] == pytest.approx(np_["gross_profit"] - np_["operating_expenses"], abs=0.05)
    # Marketing surge is real in the synthetic data and should be surfaced
    assert any(u["value"] in ("Marketing", "Advertising") for u in ov["expenses"]["unusual_increases"])
    c = ov["customers"]
    assert c["available"] and c["total_customers"] == SALES["Customer_ID"].nunique()
    assert sum(s["customers"] for s in c["rfm_segments"]) == c["total_customers"]


def test_overview_skips_unusable_single_row_sales_dataset(client, user):
    """A one-row return file must not become the headline 'Revenue 0 / Orders 1' on dashboards and reports."""
    ws = create_workspace(client, user)
    one_row = SALES.head(1).to_csv(index=False).encode()
    upload_dataset(client, user, ws, SAMPLE_DIR / "x.csv", name="Tiny", content=one_row, filename="tiny.csv")
    upload_dataset(client, user, ws, SAMPLE_DIR / "Expenses.xlsx", name="Expenses", sheet="Expenses")
    ov = client.get(f"/api/v1/workspaces/{ws}/analytics/overview", headers=user["headers"]).json()
    assert not ov.get("sales")
    assert [s["name"] for s in ov["skipped_datasets"]] == ["Tiny"]
    assert ov["expenses"]["totals"]["expenses"] > 0


def test_query_endpoint_and_errors(client, user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv")
    r = client.post(f"/api/v1/workspaces/{ws}/analytics/query", headers=user["headers"], json={
        "dataset_id": ds["id"], "dimensions": ["Category"], "measures": [{"column": "Sales", "agg": "sum"}]})
    assert r.status_code == 200 and len(r.json()["rows"]) == SALES["Category"].nunique()
    r = client.post(f"/api/v1/workspaces/{ws}/analytics/query", headers=user["headers"], json={
        "dataset_id": ds["id"], "dimensions": ["Nope"], "measures": []})
    assert r.status_code == 422


def test_regional_insight_flags_spike_inflated_comparison():
    """A single bulk-order month in the prior window must not be reported as a regional collapse."""
    import pandas as pd

    from app.analytics import insights

    rows = []
    for month in pd.period_range("2026-01", "2026-12", freq="M"):
        for region, base in (("North", 1000.0), ("South", 1000.0), ("East", 1000.0)):
            amount = base * (8 if (region == "North" and str(month) == "2026-08") else 1)
            rows.append({"Date": month.to_timestamp() + pd.Timedelta(days=27), "Region": region, "Sales": amount})
    df = pd.DataFrame(rows)
    out = insights.regional_trend_insights(df, {"revenue": "Sales", "date": "Date", "region": "Region"})
    assert len(out) == 1
    assert out[0]["severity"] == "info"
    assert "spike" in out[0]["title"] and out[0]["metrics"]["spike_month"] == "2026-08"


def test_monthly_aggregate_with_source_column_named_period():
    import pandas as pd
    from app.analytics.engine import aggregate
    df = pd.DataFrame({"Invoice date": pd.to_datetime(["2025-01-05", "2025-01-20", "2025-02-03"]),
                       "Period": pd.to_datetime(["2025-01-01"] * 3), "Amount": [10.0, 20.0, 5.0]})
    res = aggregate(df, {"date_dimension": {"column": "Invoice date", "grain": "month"},
                         "measures": [{"column": "Amount", "agg": "sum", "alias": "total"}]})
    assert [r["total"] for r in res["rows"]] == [30.0, 5.0]
    res = aggregate(df, {"date_dimension": {"column": "Invoice date", "grain": "month"},
                         "measures": [{"column": "Amount", "agg": "sum", "alias": "total"}], "sort": {"by": "total", "desc": True}})
    assert res["rows"][0]["total"] == 30.0
