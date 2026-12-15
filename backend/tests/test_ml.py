import numpy as np
import pandas as pd
import pytest

from app.ml import anomaly, forecasting
from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset


def _monthly(n, trend=100.0, season=True, noise=5.0, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-01-01", periods=n, freq="MS")
    y = 1000 + trend * np.arange(n) + (200 * np.sin(2 * np.pi * idx.month / 12) if season else 0) + rng.normal(0, noise, n)
    return pd.DataFrame({"Date": idx + pd.Timedelta(days=27), "Sales": y})


def test_forecast_chronological_split_and_metrics():
    df = _monthly(36)
    r = forecasting.forecast(df, "Date", "Sales", "month", 6)
    assert r["status"] == "ok" and len(r["forecast"]) == 6
    assert r["train_size"] + r["test_size"] == 36
    # test periods are the LAST periods (chronological, no leakage)
    assert r["test"][-1]["period"] == r["history"][-1]["period"]
    assert r["test"][0]["period"] > r["history"][r["train_size"] - 1]["period"]
    assert all(m["status"] == "ok" for m in r["models"]) or r["best_model"]
    assert r["metrics"]["mape"] is not None and r["metrics"]["mape"] < 10
    assert all(f["lower"] <= f["value"] <= f["upper"] for f in r["forecast"])
    # forecast continues the upward trend
    assert r["forecast"][-1]["value"] > r["history"][-12]["actual"]


def test_forecast_refuses_short_history():
    r = forecasting.forecast(_monthly(8), "Date", "Sales", "month", 3)
    assert r["status"] == "insufficient_data" and "forecast" not in r


def test_forecast_of_non_negative_series_never_goes_negative():
    # Steep decline + noise: an unclipped linear trend / RMSE interval would dip below zero.
    df = _monthly(24, trend=-45.0, season=False, noise=120.0, seed=3)
    df["Sales"] = df["Sales"].clip(lower=0)
    r = forecasting.forecast(df, "Date", "Sales", "month", 12)
    assert r["status"] == "ok"
    assert all(f["lower"] >= 0 and f["value"] >= 0 for f in r["forecast"])
    assert all(f["lower"] <= f["value"] <= f["upper"] for f in r["forecast"])


def test_mape_skipped_with_zero_actuals():
    df = _monthly(30)
    df.loc[27:, "Sales"] = 0.0
    r = forecasting.forecast(df, "Date", "Sales", "month", 3)
    assert r["metrics"]["mape"] is None


def test_isolation_forest_finds_injected_outliers():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"Sales": rng.normal(100, 10, 1000), "Qty": rng.normal(5, 1, 1000)})
    df.loc[[10, 500, 900], ["Sales", "Qty"]] = [[5000, 80], [4000, 60], [6000, 90]]
    r = anomaly.detect_records(df, ["Sales", "Qty"], 0.005)
    rows = {a["row"] for a in r["anomalies"][:3]}
    assert rows == {10, 500, 900}
    assert all(a["severity"] == "high" for a in r["anomalies"][:3])
    assert "fraud" in r["note"].lower() and "not evidence" in r["note"].lower()


def test_severity_is_spread_on_heavy_tailed_data():
    """Heavy-tailed data must not make every flagged record 'high'."""
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"Sales": rng.lognormal(6, 1.2, 20000), "Qty": rng.poisson(3, 20000) + 1})
    r = anomaly.detect_records(df, ["Sales", "Qty"], 0.01)
    c = r["severity_counts"]
    assert c["high"] < r["returned"] and c["high"] > 0 and (c["medium"] + c["low"]) > 0


def test_anomaly_and_forecast_api(client, user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv")
    h = user["headers"]
    r = client.post(f"/api/v1/workspaces/{ws}/anomalies", headers=h, json={"dataset_id": ds["id"], "contamination": 0.01})
    assert r.status_code == 201
    a = r.json()
    assert a["anomaly_count"] > 0 and a["summary"]["scatter"]["anomalies"]
    assert client.get(f"/api/v1/workspaces/{ws}/anomalies/{a['id']}", headers=h).status_code == 200
    r = client.post(f"/api/v1/workspaces/{ws}/forecasts", headers=h, json={"dataset_id": ds["id"], "horizon": 6})
    assert r.status_code == 201
    f = r.json()
    assert f["status"] == "ok" and f["target_column"] == "Sales" and len(f["forecast"]) == 6
    assert {m["model"] for m in f["models"]} == {"moving_average", "linear_regression", "exponential_smoothing", "arima"}
    assert len(client.get(f"/api/v1/workspaces/{ws}/forecasts", headers=h).json()) == 1
    r = client.post(f"/api/v1/workspaces/{ws}/forecasts", headers=h, json={"dataset_id": ds["id"], "target_column": "Region"})
    assert r.status_code in (201, 422)
