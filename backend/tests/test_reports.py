import csv
import io

from openpyxl import load_workbook

from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset


def test_reports_all_formats(client, user, other_user):
    ws = create_workspace(client, user)
    h = user["headers"]
    assert client.post(f"/api/v1/workspaces/{ws}/reports", headers=h, json={"format": "pdf"}).status_code == 409
    upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales")
    upload_dataset(client, user, ws, SAMPLE_DIR / "Expenses.xlsx", name="Expenses", sheet="Expenses")

    r = client.post(f"/api/v1/workspaces/{ws}/reports", headers=h, json={"format": "pdf", "title": "Q4 Review"})
    assert r.status_code == 201, r.text
    rep = r.json()
    assert {"executive_summary", "revenue", "expenses", "profitability", "products", "regions", "customers", "forecasts"} <= set(rep["sections"])
    assert "anomalies" not in rep["sections"]  # no anomaly run yet → section omitted
    pdf = client.get(f"/api/v1/workspaces/{ws}/reports/{rep['id']}/download", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and len(pdf.content) > 5000

    r = client.post(f"/api/v1/workspaces/{ws}/reports", headers=h, json={"format": "xlsx"})
    x = client.get(f"/api/v1/workspaces/{ws}/reports/{r.json()['id']}/download", headers=h)
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames[0] == "Report" and len(wb.sheetnames) > 5
    assert "Generated" in [c.value for c in wb["Report"]["A"]]

    r = client.post(f"/api/v1/workspaces/{ws}/reports", headers=h, json={"format": "csv", "sections": ["business_performance"]})
    c = client.get(f"/api/v1/workspaces/{ws}/reports/{r.json()['id']}/download", headers=h)
    rows = list(csv.reader(io.StringIO(c.content.decode("utf-8-sig"))))
    assert rows[0] == ["report", "Executive Business Report"]
    assert any(r_[0] == "dataset" for r_ in rows)
    assert all(r_[0] in ("report", "workspace", "generated", "dataset", "1. Business Performance") for r_ in rows)

    hist = client.get(f"/api/v1/workspaces/{ws}/reports", headers=h).json()
    assert len(hist) == 3
    # isolation
    assert client.get(f"/api/v1/workspaces/{ws}/reports/{rep['id']}/download", headers=other_user["headers"]).status_code == 404
    assert client.post(f"/api/v1/workspaces/{ws}/reports", headers=h, json={"sections": ["bogus"]}).status_code == 422


def test_report_for_purchase_register_only(client, user):
    from tests.test_purchase_register import purchase_register_xlsx
    ws = create_workspace(client, user)
    h = user["headers"]
    data, _ = purchase_register_xlsx()
    upload_dataset(client, user, ws, None, name="Purchases", sheet="Inward ", content=data, filename="Purchases.xlsx")
    for fmt in ("pdf", "xlsx", "csv"):
        r = client.post(f"/api/v1/workspaces/{ws}/reports", headers=h, json={"format": fmt, "title": "Spend review"})
        assert r.status_code == 201, r.text
        rep = r.json()
        assert {"executive_summary", "expenses", "forecasts"} <= set(rep["sections"])
        assert not {"revenue", "products", "regions"} & set(rep["sections"])
        f = client.get(f"/api/v1/workspaces/{ws}/reports/{rep['id']}/download", headers=h)
        assert f.status_code == 200 and len(f.content) > 500
    rows = list(csv.reader(io.StringIO(f.content.decode("utf-8-sig"))))
    flat = " ".join(" ".join(r_) for r_ in rows)
    assert "Alpha Logistics" in flat and "Freight" in flat
    # Sections are numbered consecutively even though sales sections are skipped.
    titles = list(dict.fromkeys(r_[0] for r_ in rows if r_ and r_[0][:1].isdigit()))
    assert titles[:2] == ["1. Executive Summary", "2. Expense Analysis"]
    assert [int(t.split(".")[0]) for t in titles] == list(range(1, len(titles) + 1))
    ex = client.get(f"/api/v1/workspaces/{ws}/ai/executive-summary", headers=h).json()
    assert any(f_.startswith("Total spend") for f_ in ex["summary"]["facts"])
    assert any("Largest vendor" in f_ for f_ in ex["summary"]["facts"])
