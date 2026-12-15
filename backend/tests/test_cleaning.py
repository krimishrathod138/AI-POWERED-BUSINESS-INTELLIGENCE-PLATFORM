import pandas as pd
import pytest

from app.analytics import cleaning
from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset


def _df():
    return pd.DataFrame({
        "Region": [" North", "north", "South ", None, "SOUTH", "South "],
        "Sales": [100.0, None, 300.0, 400.0, -50.0, 300.0],
        "Qty": [1, 2, 3, 4, 5, 3],
    })


def test_fill_missing_strategies():
    out, info = cleaning.apply(_df(), "fill_missing", {"columns": ["Sales"], "strategy": "median"})
    assert out["Sales"].isna().sum() == 0 and info["cells_changed"] == 1
    assert out.loc[1, "Sales"] == 300.0
    out, _ = cleaning.apply(_df(), "fill_missing", {"columns": ["Region"], "strategy": "constant", "value": "Unknown"})
    assert out.loc[3, "Region"] == "Unknown"
    out, info = cleaning.apply(_df(), "fill_missing", {"columns": ["Sales"], "strategy": "drop_rows"})
    assert info["rows_after"] == 5
    with pytest.raises(cleaning.CleaningError):
        cleaning.apply(_df(), "fill_missing", {"columns": ["Region"], "strategy": "mean"})


def test_text_standardization_and_duplicates():
    out, _ = cleaning.apply(_df(), "standardize_text", {"columns": ["Region"], "case": "title"})
    assert set(out["Region"].dropna()) == {"North", "South"}
    out2, info = cleaning.apply(out, "drop_duplicates", {})
    assert info["rows_before"] - info["rows_after"] == 1  # rows 2 and 5 become identical ("South",300,3)


def test_rename_convert_filter_outliers():
    out, _ = cleaning.apply(_df(), "rename_columns", {"mapping": {"Qty": "Quantity"}})
    assert "Quantity" in out.columns
    with pytest.raises(cleaning.CleaningError):
        cleaning.apply(_df(), "rename_columns", {"mapping": {"Qty": "Sales"}})
    df = pd.DataFrame({"Amount": ["1,200", "$50", "N/A", "7"]})
    out, info = cleaning.apply(df, "convert_type", {"column": "Amount", "to": "numeric"})
    assert out["Amount"].tolist()[:2] == [1200.0, 50.0] and "could not be converted" in info["summary"]
    out, info = cleaning.apply(_df(), "filter_rows", {"conditions": [{"column": "Sales", "op": "lt", "value": 0}], "mode": "remove"})
    assert info["rows_after"] == 5 and (out["Sales"].dropna() >= 0).all()
    big = pd.DataFrame({"x": [10, 11, 12, 10, 11, 1000]})
    out, info = cleaning.apply(big, "handle_outliers", {"column": "x", "action": "flag"})
    assert out["x_is_outlier"].sum() == 1 and info["rows_after"] == 6  # flag never deletes records


def test_issue_detection():
    issues = cleaning.detect_issues(_df())
    types = {i["type"] for i in issues}
    assert {"missing", "whitespace", "inconsistent_case", "invalid_values"} <= types


def test_cleaning_api_versions_and_revert(client, user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Data_Quality_Issues.csv", name="Messy")
    base = f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/cleaning"
    h = user["headers"]
    issues = client.get(f"{base}/issues", headers=h).json()["issues"]
    assert any(i["type"] == "duplicates" for i in issues)

    body = {"operation": "drop_duplicates", "params": {"keep": "first"}}
    prev = client.post(f"{base}/preview", headers=h, json=body).json()
    assert prev["rows_before"] - prev["rows_after"] >= 40
    # preview does not create a version
    assert len(client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/versions", headers=h).json()) == 1

    res = client.post(f"{base}/apply", headers=h, json=body).json()
    assert res["version"] == 2
    res = client.post(f"{base}/apply", headers=h, json={"operation": "trim_whitespace", "params": {}}).json()
    assert res["version"] == 3
    res = client.post(f"{base}/apply", headers=h, json={"operation": "standardize_text", "params": {"columns": ["Region"], "case": "title"}}).json()
    detail = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}", headers=h).json()
    assert detail["version"] == 4
    hist = client.get(f"{base}/history", headers=h).json()
    assert [x["operation"] for x in hist] == ["drop_duplicates", "trim_whitespace", "standardize_text"]

    versions = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/versions", headers=h).json()
    v1 = versions[0]
    r = client.post(f"{base}/revert", headers=h, json={"version_id": v1["id"]})
    assert r.json()["version"] == 1
    detail = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}", headers=h).json()
    assert detail["row_count"] == v1["row_count"]
    # original upload untouched
    raw = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/download", params={"original": True}, headers=h).content
    assert raw == (SAMPLE_DIR / "Sales_Data_Quality_Issues.csv").read_bytes()


def test_cleaning_rejects_bad_params(client, user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv")
    base = f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/cleaning"
    r = client.post(f"{base}/apply", headers=user["headers"], json={"operation": "drop_columns", "params": {"columns": ["Nope"]}})
    assert r.status_code == 422
    r = client.post(f"{base}/apply", headers=user["headers"], json={"operation": "eval_python", "params": {}})
    assert r.status_code == 422
    r = client.get(f"{base}/outliers", headers=user["headers"], params={"column": "Sales"})
    assert r.status_code == 200 and r.json()["outlier_count"] > 0
