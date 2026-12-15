"""Real-world accounting export: title rows above the header, totals + summary tables below the data.

Regression tests for an uploaded purchase register that was imported as column_1…column_N and made the
AI analyst answer "I couldn't find a revenue column".
"""
import io
from datetime import date

import openpyxl
import pandas as pd
import pytest

from app.ai import fallback
from app.analytics import ingestion
from app.analytics.profiler import profile_frame
from app.analytics.roles import dataset_kind
from tests.conftest import create_workspace, upload_dataset

VENDORS = ["Alpha Logistics", "Beta Stationers", "Gamma Telecom", "Delta Consultants", "Epsilon Rentals"]
NATURE = ["Freight", "Office supplies", "Telephone", "Professional fees", "Rent"]
HEADER = ["Sr no", "Name of the Vendor", "GSTIN", "Nature of expenses", "Invoice No. As per Books", "Invoice date as per books",
          "Taxable Amount", "CGST", "SGST", "Invoice Amount", "Eligibility", "Period"]


def _rows(n: int = 60, months: tuple[int, ...] = (4, 5, 6)):
    out = []
    for i in range(n):
        taxable = 1000.0 + 137 * (i % 11) + (5000 if i % 5 == 3 else 0)
        m = months[i % len(months)]
        out.append([i + 1, VENDORS[i % 5], f"27AAAAA{i:04d}A1Z5", NATURE[i % 5], f"INV-{1000 + i}", date(2025, m, 1 + i % 27),
                    taxable, round(taxable * 0.09, 2), round(taxable * 0.09, 2), round(taxable * 1.18, 2), "Eligible", date(2025, m, 1)])
    return out


def purchase_register_xlsx(months: tuple[int, ...] = (4, 5, 6)) -> tuple[bytes, list[list]]:
    rows = _rows(months=months)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inward "  # trailing space, as in the real file
    ws.append([])
    ws.append(["ACME TRADING PRIVATE LIMITED"])
    ws.append(["Purchase Register for FY 2025-26"])
    ws.append([None] * 6 + [sum(r[6] for r in rows), None, None, sum(r[9] for r in rows)])  # totals above the header
    ws.append(HEADER)
    for r in rows:
        ws.append(r)
    ws.append([])
    ws.append([None, "Total", None, None, None, None, sum(r[6] for r in rows), None, None, sum(r[9] for r in rows)])
    ws.append([])
    ws.append([None, "Particulars", "Amount"])
    ws.append([None, "Eligible ITC", 12345.0])
    ws.append([None, "Ineligible ITC", 678.0])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), rows


def test_header_and_footer_detection():
    data, rows = purchase_register_xlsx()
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    assert list(df.columns)[:4] == ["Sr no", "Name of the Vendor", "GSTIN", "Nature of expenses"]
    assert len(df) == len(rows)
    assert df.attrs["ingestion"]["header_row"] == 5 and df.attrs["ingestion"]["skipped_top_rows"] == 4
    assert df.attrs["ingestion"]["footer_rows_removed"] >= 4
    assert pd.api.types.is_numeric_dtype(df["Invoice Amount"])
    assert df["Invoice Amount"].sum() == pytest.approx(sum(r[9] for r in rows))


def test_clean_files_are_unchanged():
    csv = b"Date,Region,Sales\n2025-01-01,North,10\n2025-01-02,South,20\n2025-01-03,East,30\n"
    df = ingestion.read_table(csv, ".csv")
    assert list(df.columns) == ["Date", "Region", "Sales"] and len(df) == 3
    assert df.attrs["ingestion"]["skipped_top_rows"] == 0 and df.attrs["ingestion"]["footer_rows_removed"] == 0


def test_csv_with_title_rows():
    csv = (b"Monthly purchase report\nGenerated 2025-07-01\n\nVendor,Amount,Date\nA,10,2025-01-01\nB,20,2025-01-02\n"
           b"C,30,2025-01-03\nD,40,2025-01-04\n\nTotal,100,\n")
    df = ingestion.read_table(csv, ".csv")
    assert list(df.columns) == ["Vendor", "Amount", "Date"] and len(df) == 4
    assert df["Amount"].sum() == 100


def test_purchase_register_roles():
    data, _ = purchase_register_xlsx()
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    roles = profile_frame(df)["roles"]
    assert roles["vendor"] == "Name of the Vendor"
    assert roles["expense_category"] == "Nature of expenses"
    assert roles["expense"] == "Invoice Amount"
    assert "revenue" not in roles
    assert dataset_kind(roles) == "expenses"


@pytest.fixture()
def register(client, user):
    ws = create_workspace(client, user)
    data, rows = purchase_register_xlsx()
    r = client.post(f"/api/v1/workspaces/{ws}/uploads", headers=user["headers"], files={"file": ("Purchase_Register.xlsx", data)})
    assert r.status_code == 200
    assert any("row 5" in n for n in r.json()["ingestion_notes"])
    ds = upload_dataset(client, user, ws, None, name="Purchase Register", sheet="Inward ", content=data, filename="Purchase_Register.xlsx")
    assert ds["kind"] == "expenses" and ds["row_count"] == len(rows)
    conv = client.post(f"/api/v1/workspaces/{ws}/ai/conversations", headers=user["headers"], json={}).json()
    return ws, ds, conv, rows


def _ask(client, user, ws, conv, q):
    r = client.post(f"/api/v1/workspaces/{ws}/ai/conversations/{conv['id']}/messages", headers=user["headers"], json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()["payload"]


def test_ai_answers_purchase_register_questions(client, user, register):
    ws, ds, conv, rows = register
    total = sum(r[9] for r in rows)
    p = _ask(client, user, ws, conv, "what is the data")
    assert p["intent"] == "overview" and not p.get("unanswerable")
    assert "60 rows" in p["answer"] and "expense / purchase" in p["answer"]

    p = _ask(client, user, ws, conv, "What is my total spend?")
    assert not p.get("unanswerable") and "revenue" not in p["answer"].lower()
    assert f"{total:,.0f}" in p["answer"]

    p = _ask(client, user, ws, conv, "Which vendors do I spend the most with?")
    assert p["intent"] == "vendors"
    by_vendor = pd.Series({v: sum(r[9] for r in rows if r[1] == v) for v in VENDORS}).sort_values(ascending=False)
    assert by_vendor.index[0] in p["answer"]
    assert p["rows"][0]["amount"] == pytest.approx(by_vendor.iloc[0], abs=0.01)

    p = _ask(client, user, ws, conv, "What are my biggest expenses?")
    assert p["intent"] == "expense_breakdown" and not p.get("unanswerable")

    p = _ask(client, user, ws, conv, "Show invoice amount by vendor")
    assert p["intent"] == "breakdown" and p["rows"][0]["Name of the Vendor"] == by_vendor.index[0]

    p = _ask(client, user, ws, conv, "average taxable amount")
    assert p["intent"] == "column_metric"
    assert p["rows"][0]["avg_taxable_amount"] == pytest.approx(sum(r[6] for r in rows) / len(rows), rel=1e-6)

    # unanswerable questions suggest things that make sense for this data (no revenue questions)
    p = _ask(client, user, ws, conv, "What is the meaning of life?")
    assert p.get("unanswerable") and p["followups"]
    assert not any("revenue" in f.lower() for f in p["followups"])

    st = client.get(f"/api/v1/workspaces/{ws}/ai/status", headers=user["headers"]).json()
    assert "Which vendors do I spend the most with?" in st["suggested_questions"]
    assert not any("revenue" in q.lower() for q in st["suggested_questions"])


def test_status_rejects_foreign_dataset_ids(client, user, other_user, register):
    ws, ds, conv, rows = register
    other_ws = create_workspace(client, other_user, "Other")
    r = client.get(f"/api/v1/workspaces/{other_ws}/ai/status", params={"dataset_ids": [ds["id"]]}, headers=other_user["headers"])
    assert r.status_code == 404


def test_reimport_creates_new_version(client, user, register):
    ws, ds, conv, rows = register
    r = client.post(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/reimport", headers=user["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2 and "row 5" in r.json()["note"]
    d = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}", headers=user["headers"]).json()
    assert d["version"] == 2 and d["row_count"] == len(rows)


def test_reimport_requires_analyst(client, user, other_user, register):
    ws, ds, conv, rows = register
    r = client.post(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/reimport", headers=other_user["headers"])
    assert r.status_code == 404  # non-members don't learn the workspace exists


def test_expense_trend_with_single_month_does_not_crash():
    data, _ = purchase_register_xlsx(months=(5,))
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    ctx = fallback.Context([fallback.DS("d1", "Purchases", "purchases", df, profile_frame(df)["roles"])])
    p = fallback.answer(ctx, "How are my expenses trending?")
    assert p["intent"] == "expense_growth" and p.get("unanswerable") is True
    assert "months" in p["answer"]


def test_revenue_question_on_expense_data_says_revenue_is_missing():
    data, rows = purchase_register_xlsx()
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    ctx = fallback.Context([fallback.DS("d1", "Purchases", "purchases", df, profile_frame(df)["roles"])])
    p = fallback.answer(ctx, "what is the total revenue")
    assert p["answer"].startswith("There is no revenue/sales column")
    assert f"{sum(r[9] for r in rows):,.0f}" in p["answer"]
    assert "How are my expenses trending?" in fallback.suggestions(ctx, 8)
    one = ingestion.read_table(purchase_register_xlsx(months=(5,))[0], ".xlsx", "Inward ")
    ctx1 = fallback.Context([fallback.DS("d1", "P", "p", one, profile_frame(one)["roles"])])
    assert "How are my expenses trending?" not in fallback.suggestions(ctx1, 8)


def test_column_metric_multiple_columns_and_filters():
    data, rows = purchase_register_xlsx()
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    ctx = fallback.Context([fallback.DS("d1", "Purchases", "purchases", df, profile_frame(df)["roles"])])
    p = fallback.answer(ctx, "What is the total taxable amount and total IGST?")
    p = fallback.answer(ctx, "What is the total taxable amount and total CGST?")
    assert p["intent"] == "column_metric"
    assert list(p["rows"][0].values()) == pytest.approx([sum(r[6] for r in rows), sum(r[7] for r in rows)])
    p = fallback.answer(ctx, "What is the average invoice amount for Rent?")
    rent = [r[9] for r in rows if r[3] == "Rent"]
    assert p["rows"][0]["avg_invoice_amount"] == pytest.approx(sum(rent) / len(rent))
    assert "Nature of expenses = Rent" in p["answer"] and len(p["rows"][0]) == 1
    # a condition the engine can't map is not silently ignored
    p = fallback.answer(ctx, "What is the total invoice amount for invoices above 5000?")
    assert p.get("intent") != "column_metric"


def test_serial_number_column_is_identifier_not_measure():
    data, _ = purchase_register_xlsx()
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    cols = {c["name"]: c for c in profile_frame(df)["columns"]}
    assert cols["Sr no"]["is_identifier"] and cols["Sr no"]["semantic_type"] == "identifier"
    assert not cols["Invoice Amount"]["is_identifier"]


def test_expense_kpis_and_insights_for_purchase_register():
    from app.analytics import kpis, insights
    data, rows = purchase_register_xlsx()
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    roles = profile_frame(df)["roles"]
    k = kpis.expense_kpis(df, roles)
    assert k["vendor_concentration"]["vendors"] == len(VENDORS)
    assert k["vendors"][0]["amount"] == pytest.approx(max(sum(r[9] for r in rows if r[1] == v) for v in VENDORS), abs=0.01)
    assert k["largest_transactions"][0]["amount"] == pytest.approx(max(r[9] for r in rows), abs=0.01)
    titles = [i["title"] for i in insights.expense_insights(k)]
    assert any("largest expense category" in t for t in titles)
    assert any("Vendor concentration" in t for t in titles)
    one = ingestion.read_table(purchase_register_xlsx(months=(5,))[0], ".xlsx", "Inward ")
    k1 = kpis.expense_kpis(one, profile_frame(one)["roles"])
    assert any("Only one month" in i["title"] for i in insights.expense_insights(k1))


def test_how_many_per_group_counts_rows():
    data, rows = purchase_register_xlsx()
    df = ingestion.read_table(data, ".xlsx", "Inward ")
    ctx = fallback.Context([fallback.DS("d1", "P", "p", df, profile_frame(df)["roles"])])
    p = fallback.answer(ctx, "How many invoices per vendor?")
    assert p["columns"][-1] == "count"
    assert sum(r["count"] for r in p["rows"]) == len(rows)


def test_empty_filter_value_is_ignored():
    from app.analytics.engine import aggregate
    df = pd.DataFrame({"v": ["a", "b"], "x": [1.0, 2.0]})
    res = aggregate(df, {"measures": [{"column": "x", "agg": "sum", "alias": "s"}], "filters": [{"column": "v", "op": "eq", "value": ""}]})
    assert res["rows"][0]["s"] == 3.0
