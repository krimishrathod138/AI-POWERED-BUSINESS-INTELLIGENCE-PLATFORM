import io

import pandas as pd

from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset


def test_csv_upload_profile_and_roles(client, user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales 3k")
    assert ds["row_count"] == 3000
    assert ds["kind"] == "sales"
    cfg = ds["metric_config"]
    assert cfg["revenue"] == "Sales" and cfg["cost"] == "Cost" and cfg["date"] == "Order_Date"
    assert cfg["product"] == "Product" and cfg["region"] == "Region" and cfg["quantity"] == "Quantity"
    types = {c["name"]: c["semantic_type"] for c in ds["columns"]}
    assert types["Order_Date"] == "date"
    assert types["Sales"] == "numeric"
    assert types["Region"] == "categorical"
    assert types["Order_ID"] == "identifier"

    prof = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/profile", headers=user["headers"]).json()
    assert prof["row_count"] == 3000 and prof["column_count"] == 15
    assert prof["duplicate_rows"] == 0
    sales_col = next(c for c in prof["columns"] if c["name"] == "Sales")
    df = pd.read_csv(SAMPLE_DIR / "Sales_Sample_3k.csv")
    assert abs(sales_col["stats"]["sum"] - df["Sales"].sum()) < 0.01
    assert abs(sales_col["stats"]["median"] - df["Sales"].median()) < 0.01


def test_xlsx_upload_with_sheet_selection(client, user):
    ws = create_workspace(client, user)
    data = (SAMPLE_DIR / "Product_Data.xlsx").read_bytes()
    r = client.post(f"/api/v1/workspaces/{ws}/uploads", headers=user["headers"], files={"file": ("Product_Data.xlsx", data)})
    staged = r.json()
    assert staged["sheets"] == ["Products", "README"]
    assert staged["duplicate_of"] is None
    r = client.get(f"/api/v1/workspaces/{ws}/uploads/{staged['upload_id']}/preview", params={"sheet": "README"}, headers=user["headers"])
    assert r.json()["columns"][0]["name"] == "Notice"
    r = client.post(f"/api/v1/workspaces/{ws}/uploads/{staged['upload_id']}/import", headers=user["headers"],
                    json={"name": "Products", "sheet": "Products"})
    assert r.status_code == 201
    ds = client.get(f"/api/v1/workspaces/{ws}/datasets/{r.json()['id']}", headers=user["headers"]).json()
    assert ds["status"] == "ready" and ds["row_count"] == 38 and ds["sheet_name"] == "Products"
    # duplicate detection on re-upload
    r = client.post(f"/api/v1/workspaces/{ws}/uploads", headers=user["headers"], files={"file": ("Product_Data.xlsx", data)})
    assert r.json()["duplicate_of"]["id"] == ds["id"]
    r = client.post(f"/api/v1/workspaces/{ws}/uploads/{r.json()['upload_id']}/import", headers=user["headers"], json={"name": "Again"})
    assert r.status_code == 409


def test_upload_validation(client, user):
    ws = create_workspace(client, user)
    h = user["headers"]
    assert client.post(f"/api/v1/workspaces/{ws}/uploads", headers=h, files={"file": ("x.exe", b"MZ...")}).status_code == 415
    assert client.post(f"/api/v1/workspaces/{ws}/uploads", headers=h, files={"file": ("x.xlsx", b"not a zip")}).status_code == 422
    assert client.post(f"/api/v1/workspaces/{ws}/uploads", headers=h, files={"file": ("x.csv", b"")}).status_code == 422
    # path traversal in filename is neutralised
    r = client.post(f"/api/v1/workspaces/{ws}/uploads", headers=h, files={"file": ("../../evil.csv", b"a,b\n1,2\n")})
    assert r.status_code == 200
    r = client.post(f"/api/v1/workspaces/{ws}/uploads/{r.json()['upload_id']}/import", headers=h, json={"name": "evil"})
    ds = client.get(f"/api/v1/workspaces/{ws}/datasets/{r.json()['id']}", headers=h).json()
    assert ds["original_filename"] == "evil.csv"
    # invalid upload ids are rejected
    assert client.get(f"/api/v1/workspaces/{ws}/uploads/..%2F..%2Fx/preview", headers=h).status_code == 404


def test_original_file_preserved_and_preview(client, user):
    ws = create_workspace(client, user)
    raw = b"Date,Region,Sales\n2025-01-01, North ,100\n2025-01-02,South,200\n"
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "x.csv", content=raw, filename="tiny.csv")
    r = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/download", params={"original": True}, headers=user["headers"])
    assert r.content == raw
    r = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/preview", headers=user["headers"])
    assert r.json()["total"] == 2 and r.json()["columns"] == ["Date", "Region", "Sales"]
    r = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/preview", params={"search": "south"}, headers=user["headers"])
    assert r.json()["total"] == 1


def test_manual_metric_config(client, user):
    ws = create_workspace(client, user)
    raw = b"When,Area,Takings,Spend\n2025-01-01,N,100,40\n2025-02-01,S,200,90\n"
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "x.csv", content=raw, filename="odd.csv")
    r = client.put(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/metric-config", headers=user["headers"],
                   json={"roles": {"revenue": "Takings", "cost": "Spend", "region": "Area"}})
    assert r.status_code == 200
    assert r.json()["metric_config"]["revenue"] == "Takings"
    assert r.json()["kind"] == "sales"
    r = client.put(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/metric-config", headers=user["headers"],
                   json={"roles": {"revenue": "Nope"}})
    assert r.status_code == 422


def test_quality_dataset_profile(client, user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Data_Quality_Issues.csv")
    prof = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/profile", headers=user["headers"]).json()
    assert prof["duplicate_rows"] >= 40
    assert prof["missing_cells"] > 0
    assert prof["quality_score"] < 100
    kinds = {w["type"] for w in prof["warnings"]}
    assert "duplicates" in kinds and "whitespace" in kinds
