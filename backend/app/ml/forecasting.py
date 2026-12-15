"""Time-series forecasting with honest evaluation.

* Aggregates a value column to a regular frequency (month/week/day), dropping a trailing partial period.
* Refuses to forecast when history is too short.
* Chronological train/test split (no shuffling) → MAE, RMSE, MAPE (MAPE only when no actual is ~0).
* Candidate models: moving average, linear regression (trend [+ seasonal dummies]), Holt-Winters exponential
  smoothing, ARIMA. The model with the lowest holdout RMSE is refit on the full history.
* Forecasts are estimates; intervals are approximate.
"""
from __future__ import annotations

import math
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from app.analytics.profiler import json_safe

FREQS = {"month": ("MS", 12, 12), "week": ("W-MON", 52, 26), "day": ("D", 7, 60)}  # pandas freq, season, min points
DISCLAIMER = ("Forecasts are statistical estimates based on historical patterns only. They do not account for "
              "events, pricing or market changes not present in the data. Intervals are approximate.")


class ForecastError(ValueError):
    pass


def prepare_series(df: pd.DataFrame, date_col: str, value_col: str, freq: str = "month", agg: str = "sum") -> tuple[pd.Series, bool]:
    if freq not in FREQS:
        raise ForecastError("frequency must be month, week or day")
    if date_col not in df.columns or value_col not in df.columns:
        raise ForecastError("Unknown date or value column")
    d = pd.DataFrame({"t": pd.to_datetime(df[date_col], errors="coerce"), "v": pd.to_numeric(df[value_col], errors="coerce")}).dropna()
    if d.empty:
        raise ForecastError("No valid date/value pairs")
    pfreq = FREQS[freq][0]
    s = d.set_index("t")["v"].resample(pfreq).agg(agg if agg in ("sum", "mean") else "sum")
    s = s.asfreq(pfreq, fill_value=0.0)
    last = d["t"].max()
    partial = False
    if freq == "month" and last.day < 25:
        partial = True
    elif freq == "week" and last.weekday() < 6:
        partial = (last - s.index[-1]).days < 6
    if partial and len(s) > 1:
        s = s.iloc[:-1]
    return s.astype(float), partial


def _metrics(actual: np.ndarray, pred: np.ndarray) -> dict:
    err = actual - pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(math.sqrt(np.mean(err ** 2)))
    mape = None
    if np.all(np.abs(actual) > 1e-9 * max(1.0, float(np.abs(actual).max()))) and np.all(actual != 0):
        mape = float(np.mean(np.abs(err / actual)) * 100)
    return {"mae": round(mae, 2), "rmse": round(rmse, 2), "mape": None if mape is None else round(mape, 2)}


# ---------------------------------------------------------------- models: fit(train) -> predict(h)
def _moving_average(y: np.ndarray, h: int, window: int = 3) -> np.ndarray:
    return np.repeat(np.mean(y[-window:]), h)


def _linear(y: np.ndarray, h: int, season: int, index: pd.DatetimeIndex, future: pd.DatetimeIndex) -> np.ndarray:
    use_season = len(y) >= 2 * season and season in (12,)
    def X(idx, start):
        t = np.arange(start, start + len(idx)).reshape(-1, 1)
        if not use_season:
            return t
        dummies = np.zeros((len(idx), 11))
        for i, ts in enumerate(idx):
            if ts.month > 1:
                dummies[i, ts.month - 2] = 1
        return np.hstack([t, dummies])
    m = LinearRegression().fit(X(index, 0), y)
    return m.predict(X(future, len(y)))


def _holt_winters(y: np.ndarray, h: int, season: int) -> np.ndarray:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    seasonal = "add" if len(y) >= 2 * season else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = ExponentialSmoothing(y, trend="add", seasonal=seasonal, seasonal_periods=season if seasonal else None,
                                 initialization_method="estimated").fit()
    return m.forecast(h)


def _arima(y: np.ndarray, h: int, season: int, with_ci: bool = False):
    from statsmodels.tsa.arima.model import ARIMA

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        seasonal = (1, 1, 0, season) if len(y) >= 3 * season and season == 12 else (0, 0, 0, 0)
        m = ARIMA(y, order=(1, 1, 1), seasonal_order=seasonal).fit()
        fc = m.get_forecast(h)
    if with_ci:
        ci = np.asarray(fc.conf_int(alpha=0.05))
        return np.asarray(fc.predicted_mean), ci[:, 0], ci[:, 1]
    return np.asarray(fc.predicted_mean)


MODEL_LABELS = {
    "moving_average": "Moving average (3 periods)",
    "linear_regression": "Linear regression (trend + seasonality)",
    "exponential_smoothing": "Holt-Winters exponential smoothing",
    "arima": "ARIMA",
}


def _predict(name: str, y: np.ndarray, h: int, season: int, idx: pd.DatetimeIndex, fidx: pd.DatetimeIndex) -> np.ndarray:
    if name == "moving_average":
        return _moving_average(y, h)
    if name == "linear_regression":
        return _linear(y, h, season, idx, fidx)
    if name == "exponential_smoothing":
        return _holt_winters(y, h, season)
    if name == "arima":
        return _arima(y, h, season)
    raise ForecastError(f"Unknown model {name}")


def forecast(df: pd.DataFrame, date_col: str, value_col: str, freq: str = "month", horizon: int = 6,
             models: list[str] | None = None) -> dict:
    series, partial = prepare_series(df, date_col, value_col, freq)
    pfreq, season, min_points = FREQS[freq]
    n = len(series)
    base = {"date_column": date_col, "value_column": value_col, "frequency": freq, "horizon": horizon,
            "points": n, "partial_period_dropped": partial, "disclaimer": DISCLAIMER,
            "history": [{"period": i.strftime("%Y-%m-%d"), "actual": json_safe(round(v, 2))} for i, v in series.items()]}
    if n < min_points:
        return {**base, "status": "insufficient_data",
                "message": f"At least {min_points} {freq}ly data points are needed for a reliable forecast; only {n} available."}
    horizon = int(max(1, min(horizon, season * 2 if freq != "day" else 90)))
    test_n = int(min(max(3, round(n * 0.2)), season))
    train, test = series.iloc[:-test_n], series.iloc[-test_n:]
    names = models or list(MODEL_LABELS)
    results, test_rows = [], {i.strftime("%Y-%m-%d"): {"period": i.strftime("%Y-%m-%d"), "actual": round(v, 2)} for i, v in test.items()}
    for name in names:
        try:
            pred = _predict(name, train.values, test_n, season, train.index, test.index)
            if not np.all(np.isfinite(pred)):
                raise ForecastError("non-finite predictions")
            met = _metrics(test.values, pred)
            results.append({"model": name, "label": MODEL_LABELS[name], "status": "ok", **met})
            for i, p in zip(test.index, pred):
                test_rows[i.strftime("%Y-%m-%d")][name] = round(float(p), 2)
        except Exception as e:  # noqa: BLE001 – a failing candidate must not break the run
            results.append({"model": name, "label": MODEL_LABELS.get(name, name), "status": "failed", "error": str(e)[:200]})
    ok = [r for r in results if r["status"] == "ok"]
    if not ok:
        return {**base, "status": "failed", "message": "No model could be fitted to this series.", "models": results}
    best = min(ok, key=lambda r: r["rmse"])
    fidx = pd.date_range(series.index[-1], periods=horizon + 1, freq=pfreq)[1:]
    if best["model"] == "arima":
        values, lower, upper = _arima(series.values, horizon, season, with_ci=True)
        interval_method = "ARIMA 95% prediction interval"
    else:
        values = _predict(best["model"], series.values, horizon, season, series.index, fidx)
        steps = np.sqrt(np.arange(1, horizon + 1))
        lower, upper = values - 1.96 * best["rmse"] * steps, values + 1.96 * best["rmse"] * steps
        interval_method = "Approximate 95% interval from holdout RMSE, widening with horizon"
    if float(np.nanmin(series.values)) >= 0:
        # Sales, spend, quantities… cannot go negative: don't show impossible estimates or bounds.
        values, lower, upper = (np.clip(np.asarray(a, dtype=float), 0, None) for a in (values, lower, upper))
    fc = [{"period": i.strftime("%Y-%m-%d"), "value": round(float(v), 2), "lower": round(float(lo), 2), "upper": round(float(hi), 2)}
          for i, v, lo, hi in zip(fidx, values, lower, upper)]
    warnings_ = []
    if best.get("mape") is not None and best["mape"] > 20:
        warnings_.append(f"Holdout MAPE is {best['mape']}% – treat this forecast with caution.")
    if n < 2 * season and freq == "month":
        warnings_.append("Less than two full years of history: seasonality cannot be estimated reliably.")
    if best.get("mape") is None:
        warnings_.append("MAPE not reported because some actual values are zero.")
    return {**base, "status": "ok", "test_size": test_n, "train_size": n - test_n, "models": results,
            "best_model": best["model"], "best_model_label": best["label"], "metrics": {k: best[k] for k in ("mae", "rmse", "mape")},
            "test": list(test_rows.values()), "forecast": fc, "interval_method": interval_method,
            "forecast_total": round(float(np.sum(values)), 2), "warnings": warnings_}
