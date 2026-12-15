"""Anomaly detection: Isolation Forest (record level) + robust z-scores (time series level).

Anomalies are *statistical outliers that merit review* – they are never labelled as fraud.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from app.analytics.profiler import json_safe

NOTE = ("Anomalies are statistically unusual records or periods. They may reflect legitimate events (bulk orders, "
        "one-off payments, seasonality) and are not evidence of fraud or error without further investigation.")


class AnomalyError(ValueError):
    pass


def _robust_z(x: pd.Series) -> pd.Series:
    med = x.median()
    mad = (x - med).abs().median()
    scale = 1.4826 * mad if mad > 0 else (x.std() or 1.0)
    return (x - med) / scale


def _severity(score: float, lo: float, hi: float) -> str:
    """Severity relative to the other *flagged* records: position of the score within the flagged score range.

    Absolute score/z thresholds do not transfer between datasets (heavy-tailed sales data gives every outlier a
    huge z-score), so: top 40% of the range -> high, middle 30% -> medium, bottom 30% -> low.
    """
    if hi - lo < 1e-9:
        return "medium"
    rel = (score - lo) / (hi - lo)
    return "high" if rel >= 0.6 else "medium" if rel >= 0.3 else "low"


def detect_records(df: pd.DataFrame, features: list[str], contamination: float | str = 0.01,
                   context_cols: list[str] | None = None, max_rows: int = 500) -> dict:
    features = [f for f in features if f in df.columns and pd.api.types.is_numeric_dtype(df[f])]
    if not features:
        raise AnomalyError("Select at least one numeric column")
    if len(df) < 20:
        raise AnomalyError("At least 20 records are required for anomaly detection")
    X = df[features].apply(pd.to_numeric, errors="coerce")
    X = X.fillna(X.median())
    Xs = RobustScaler().fit_transform(X.values)
    # Fit once with contamination="auto" (skips sklearn's internal scoring pass), score once, and derive the
    # label threshold from the requested contamination ourselves – identical semantics, one scoring pass.
    model = IsolationForest(n_estimators=150, contamination="auto", random_state=42, n_jobs=1)
    raw = -model.fit(Xs).score_samples(Xs)  # higher = more anomalous
    if contamination == "auto":
        labels = np.where(-raw < model.offset_, -1, 1)
    else:
        labels = np.where(raw > np.percentile(raw, 100.0 * (1 - float(contamination))), -1, 1)
    norm = (raw - raw.min()) / (raw.max() - raw.min() or 1)
    z = X.apply(_robust_z)
    idx = np.where(labels == -1)[0]
    idx = idx[np.argsort(-norm[idx])][:max_rows]
    med = X.median()
    ctx = [c for c in (context_cols or []) if c in df.columns and c not in features]
    zv, xv = z.to_numpy(), X.to_numpy()
    rec_cols = ctx + features
    rec_vals = df[rec_cols].iloc[idx].to_dict("records") if len(idx) else []
    lo, hi = (float(norm[idx].min()), float(norm[idx].max())) if len(idx) else (0.0, 0.0)
    anomalies = []
    for k, i in enumerate(idx):
        zi = zv[i]
        order = np.argsort(-np.abs(zi))
        parts = []
        for j in order[:2]:
            f = features[j]
            v, m = xv[i, j], med[f]
            ratio = f" ({v / m:,.1f}× the median)" if m and abs(m) > 1e-9 else ""
            parts.append(f"{f} = {v:,.2f}{ratio}, robust z = {zi[j]:+.1f}")
        max_z = float(abs(zi[order[0]]))
        record = {c: json_safe(rec_vals[k][c]) for c in rec_cols}
        anomalies.append({
            "row": int(df.index[i]), "score": round(float(norm[i]), 4), "severity": _severity(float(norm[i]), lo, hi),
            "max_abs_z": round(max_z, 2), "explanation": "; ".join(parts), "record": record,
        })
    sev = pd.Series([a["severity"] for a in anomalies]).value_counts().to_dict() if anomalies else {}
    # scatter data: sample of normal points + all anomalies for the first two features
    fx = features[0]
    fy = features[1] if len(features) > 1 else None
    normal_idx = np.where(labels == 1)[0]
    rng = np.random.default_rng(0)
    sample = rng.choice(normal_idx, min(1500, len(normal_idx)), replace=False) if len(normal_idx) else []
    def pt(i):
        return [json_safe(xv[i, 0]), json_safe(xv[i, 1]) if fy else json_safe(norm[i])]
    return {
        "method": "isolation_forest", "features": features, "contamination": contamination, "total_records": int(len(df)),
        "anomaly_count": int((labels == -1).sum()), "returned": len(anomalies),
        "severity_counts": {k: int(sev.get(k, 0)) for k in ("high", "medium", "low")},
        "anomalies": anomalies,
        "scatter": {"x": fx, "y": fy or "anomaly_score", "normal": [pt(i) for i in sample], "anomalies": [pt(i) for i in idx]},
        "note": NOTE,
    }


def detect_timeseries(df: pd.DataFrame, date_col: str, value_col: str, freq: str = "MS", threshold: float = 3.0) -> dict:
    """Flag periods whose value deviates strongly from a rolling-median baseline."""
    d = pd.DataFrame({"t": pd.to_datetime(df[date_col], errors="coerce"), "v": pd.to_numeric(df[value_col], errors="coerce")}).dropna()
    if d.empty:
        return {"series": [], "anomalies": []}
    s = d.set_index("t")["v"].resample(freq).sum()
    if len(s) < 8:
        return {"series": [{"period": i.strftime("%Y-%m-%d"), "value": json_safe(v)} for i, v in s.items()], "anomalies": [],
                "message": "Not enough periods for time-series anomaly detection"}
    baseline = s.rolling(5, center=True, min_periods=3).median()
    resid = s - baseline
    z = _robust_z(resid)
    out, series = [], []
    for t, v in s.items():
        zi = float(z.loc[t]) if not np.isnan(z.loc[t]) else 0.0
        series.append({"period": t.strftime("%Y-%m-%d"), "value": json_safe(round(v, 2)), "baseline": json_safe(round(baseline.loc[t], 2)),
                       "z": round(zi, 2)})
        if abs(zi) >= threshold:
            out.append({"period": t.strftime("%Y-%m-%d"), "value": json_safe(round(v, 2)), "baseline": json_safe(round(baseline.loc[t], 2)),
                        "z": round(zi, 2), "direction": "spike" if zi > 0 else "drop",
                        "severity": "high" if abs(zi) >= 2 * threshold else "medium",
                        "explanation": f"{value_col} was {v:,.2f} vs a rolling baseline of {baseline.loc[t]:,.2f} (robust z = {zi:+.1f})"})
    return {"value_column": value_col, "series": series, "anomalies": out, "threshold": threshold}
