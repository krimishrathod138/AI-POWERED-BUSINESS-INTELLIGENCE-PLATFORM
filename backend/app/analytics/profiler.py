"""Dataset profiling: types, missing values, duplicates, distributions, quality score."""
from __future__ import annotations

import math
import re

import numpy as np
import pandas as pd

from app.analytics.roles import dataset_kind, detect_roles
from app.utils.frames import is_text

_ID_NAME = re.compile(r"(^id$|[_ ]id$|^id[_ ]|uuid|guid|code$|[_ .]no\.?$|number$|^sku$|^s\.?\s*no\.?$|^sr\.?\s*no|serial|^#$|^sl\.?\s*no)", re.I)


def _clean(v):
    """Convert numpy/pandas scalars into JSON-safe Python values."""
    return json_safe(v)


def json_safe(v):
    import datetime as _dt

    if v is None or v is pd.NaT:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else round(f, 6)
    if isinstance(v, np.datetime64):
        v = pd.Timestamp(v)
    if isinstance(v, (pd.Timestamp, _dt.datetime, _dt.date)):
        if pd.isna(v):
            return None
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [json_safe(x) for x in v]
    if isinstance(v, dict):
        return {str(k): json_safe(x) for k, x in v.items()}
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v if isinstance(v, str) else str(v)


def semantic_type(s: pd.Series, n_rows: int) -> tuple[str, bool]:
    """Return (semantic_type, is_identifier)."""
    name = str(s.name)
    nunique = int(s.nunique(dropna=True))
    non_null = int(s.notna().sum())
    ratio = nunique / non_null if non_null else 0
    if pd.api.types.is_bool_dtype(s):
        return "boolean", False
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date", False
    if pd.api.types.is_numeric_dtype(s):
        if _ID_NAME.search(name) and ratio > 0.9 and pd.api.types.is_integer_dtype(s.dropna()):
            return "identifier", True
        nn = s.dropna()
        if (pd.api.types.is_integer_dtype(nn) and nunique > 20 and nunique == len(nn)
                and int(nn.max()) - int(nn.min()) + 1 == nunique):
            return "identifier", True  # 1, 2, 3 … running row numbers: never a measure
        return "numeric", False
    # strings
    if _ID_NAME.search(name) and ratio > 0.5:
        return "identifier", True
    if non_null > 20 and ratio > 0.95:
        avg_len = s.dropna().astype(str).str.len().mean()
        return ("identifier", True) if avg_len < 40 else ("text", False)
    if nunique <= max(50, int(0.05 * n_rows)) or ratio < 0.5:
        return "categorical", False
    return "text", False


def profile_column(s: pd.Series, n_rows: int) -> dict:
    st, is_id = semantic_type(s, n_rows)
    nulls = int(s.isna().sum())
    info = {
        "name": str(s.name),
        "dtype": str(s.dtype),
        "semantic_type": st,
        "is_identifier": is_id,
        "null_count": nulls,
        "null_pct": round(100 * nulls / n_rows, 2) if n_rows else 0.0,
        "unique_count": int(s.nunique(dropna=True)),
        "stats": {},
    }
    nn = s.dropna()
    if st == "numeric" and not nn.empty:
        x = nn.astype(float)
        q1, q3 = float(x.quantile(0.25)), float(x.quantile(0.75))
        iqr = q3 - q1
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        counts, edges = np.histogram(x, bins=min(20, max(5, int(math.sqrt(len(x))))))
        info["stats"] = {
            "mean": _clean(x.mean()), "std": _clean(x.std()), "min": _clean(x.min()), "max": _clean(x.max()),
            "median": _clean(x.median()), "p25": _clean(q1), "p75": _clean(q3), "sum": _clean(x.sum()),
            "zeros": int((x == 0).sum()), "negatives": int((x < 0).sum()),
            "outliers_iqr": int(((x < lo) | (x > hi)).sum()),
            "histogram": {"counts": [int(c) for c in counts], "edges": [_clean(e) for e in edges]},
        }
    elif st == "date" and not nn.empty:
        info["stats"] = {
            "min": _clean(nn.min()), "max": _clean(nn.max()), "span_days": int((nn.max() - nn.min()).days),
        }
    elif st in ("categorical", "text", "identifier", "boolean") and not nn.empty:
        vc = nn.astype(str).value_counts().head(10)
        info["stats"] = {
            "top_values": [{"value": k, "count": int(v)} for k, v in vc.items()],
            "avg_length": _clean(nn.astype(str).str.len().mean()),
            "whitespace_issues": int((nn.astype(str) != nn.astype(str).str.strip()).sum()) if is_text(s) else 0,
        }
    return info


def profile_frame(df: pd.DataFrame) -> dict:
    n_rows, n_cols = df.shape
    columns = [profile_column(df[c], n_rows) for c in df.columns]
    missing = int(df.isna().sum().sum())
    try:
        dups = int(df.duplicated().sum())
    except TypeError:
        dups = int(df.astype(str).duplicated().sum())
    total_cells = max(n_rows * n_cols, 1)
    warnings = []
    for c in columns:
        if c["null_pct"] > 20:
            warnings.append({"column": c["name"], "type": "missing", "message": f"{c['null_pct']}% of values are missing"})
        if c["stats"].get("whitespace_issues"):
            warnings.append({"column": c["name"], "type": "whitespace",
                             "message": f"{c['stats']['whitespace_issues']} values have leading/trailing spaces"})
        if c["stats"].get("negatives") and re.search(r"sales|revenue|qty|quantity|price", c["name"], re.I):
            warnings.append({"column": c["name"], "type": "invalid", "message": f"{c['stats']['negatives']} negative values"})
        if c["semantic_type"] == "numeric" and c["stats"].get("outliers_iqr", 0) > 0.05 * n_rows:
            warnings.append({"column": c["name"], "type": "outliers",
                             "message": f"{c['stats']['outliers_iqr']} potential outliers (IQR rule)"})
    if dups:
        warnings.append({"column": None, "type": "duplicates", "message": f"{dups} fully duplicated rows"})
    # Quality score: completeness (60%), uniqueness (25%), validity (15%)
    completeness = 1 - missing / total_cells
    uniqueness = 1 - (dups / n_rows if n_rows else 0)
    validity = 1 - min(1.0, sum(1 for w in warnings if w["type"] in ("invalid", "whitespace")) / max(n_cols, 1))
    score = round(100 * (0.6 * completeness + 0.25 * uniqueness + 0.15 * validity), 1)
    roles = detect_roles(columns)
    for c in columns:
        c["business_role"] = next((r for r, col in roles.items() if col == c["name"]), None)
    return {
        "row_count": n_rows,
        "column_count": n_cols,
        "missing_cells": missing,
        "missing_pct": round(100 * missing / total_cells, 2),
        "duplicate_rows": dups,
        "quality_score": score,
        "columns": columns,
        "warnings": warnings,
        "roles": roles,
        "kind": dataset_kind(roles),
        "type_summary": {
            t: sum(1 for c in columns if c["semantic_type"] == t)
            for t in ("numeric", "categorical", "date", "text", "identifier", "boolean")
        },
    }


def preview_records(df: pd.DataFrame, limit: int = 50, offset: int = 0) -> list[dict]:
    part = df.iloc[offset : offset + limit]
    return [{k: _clean(v) for k, v in row.items()} for row in part.to_dict(orient="records")]
