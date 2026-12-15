from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset


def _widgets(ds_id):
    return [
        {"dataset_id": ds_id, "title": "Revenue by month", "chart_type": "line",
         "config": {"date_dimension": {"column": "Order_Date", "grain": "month"}, "measures": [{"column": "Sales", "agg": "sum"}]}},
        {"dataset_id": ds_id, "title": "Revenue by region", "chart_type": "bar", "width": 6,
         "config": {"dimensions": ["Region"], "measures": [{"column": "Sales", "agg": "sum"}]},
         "drill_hierarchy": ["Region", "Product"]},
        {"dataset_id": ds_id, "title": "Total revenue", "chart_type": "kpi",
         "config": {"measures": [{"column": "Sales", "agg": "sum"}]}},
    ]


def test_dashboard_lifecycle_and_filtering(client, user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv")
    h, base = user["headers"], f"/api/v1/workspaces/{ws}/dashboards"
    r = client.post(base, headers=h, json={"name": "Sales overview", "widgets": _widgets(ds["id"])})
    assert r.status_code == 201
    d = r.json()
    assert len(d["widgets"]) == 3

    data = client.post(f"{base}/{d['id']}/data", headers=h, json={}).json()
    kpi_id = d["widgets"][2]["id"]
    total = data[kpi_id]["rows"][0]["sum_Sales"]
    region_rows = data[d["widgets"][1]["id"]]["rows"]
    assert abs(sum(r["sum_Sales"] for r in region_rows) - total) < 0.01

    # dashboard-level filter
    filtered = client.post(f"{base}/{d['id']}/data", headers=h, json={"filters": [{"column": "Region", "op": "eq", "value": "North"}]}).json()
    north = next(r["sum_Sales"] for r in region_rows if r["Region"] == "North")
    assert abs(filtered[kpi_id]["rows"][0]["sum_Sales"] - north) < 0.01
    # date range
    dr = client.post(f"{base}/{d['id']}/data", headers=h, json={"date_range": {"start": "2026-01-01", "end": "2026-06-30"}}).json()
    assert all("2026-01" <= r["period"][:7] <= "2026-06" for r in dr[d["widgets"][0]["id"]]["rows"])

    # update, duplicate, export/import, delete
    body = {"name": "Sales overview v2", "widgets": _widgets(ds["id"])[:2]}
    assert len(client.put(f"{base}/{d['id']}", headers=h, json=body).json()["widgets"]) == 2
    dup = client.post(f"{base}/{d['id']}/duplicate", headers=h).json()
    assert dup["name"].endswith("(copy)") and dup["widget_count"] == 2
    exported = client.get(f"{base}/{d['id']}/export", headers=h).json()
    imp = client.post(f"{base}/import", headers=h, json=exported)
    assert imp.status_code == 201
    assert len(client.get(base, headers=h).json()) == 3
    assert client.delete(f"{base}/{dup['id']}", headers=h).status_code == 204


def test_dashboard_cannot_reference_foreign_dataset(client, user, other_user):
    ws_a = create_workspace(client, user)
    ds_a = upload_dataset(client, user, ws_a, SAMPLE_DIR / "Sales_Sample_3k.csv")
    ws_b = create_workspace(client, other_user, "Other")
    r = client.post(f"/api/v1/workspaces/{ws_b}/dashboards", headers=other_user["headers"],
                    json={"name": "steal", "widgets": _widgets(ds_a["id"])})
    assert r.status_code == 422
    r = client.post(f"/api/v1/workspaces/{ws_b}/analytics/query", headers=other_user["headers"],
                    json={"dataset_id": ds_a["id"], "measures": [{"column": "Sales", "agg": "sum"}]})
    assert r.status_code == 404
