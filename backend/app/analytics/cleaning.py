"""Data cleaning operations. Each operation is pure: (df, params) -> (new_df, summary).

Nothing is removed unless the user explicitly chooses a removing strategy.
"""
from __future__ import annotations

import re
from typing import Any, Callable

import numpy as np
import pandas as pd

from app.utils.frames import is_text


class CleaningError(ValueError):
    pass


def _require_cols(df: pd.DataFrame, cols: list[str]) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise CleaningError(f"Unknown column(s): {', '.join(missing)}")


def _cols(df: pd.DataFrame, params: dict, key: str = "columns", default_all: bool = False) -> list[str]:
    cols = params.get(key)
    if not cols:
        if default_all:
            return list(df.columns)
        raise CleaningError(f"'{key}' is required")
    if isinstance(cols, str):
        cols = [cols]
    _require_cols(df, cols)
    return cols


def _cells_changed(before: pd.DataFrame, after: pd.DataFrame) -> int:
    if len(before) != len(after):
        return 0
    n = 0
    for c in after.columns:
        if c not in before.columns:
            n += int(after[c].notna().sum())
            continue
        a, b = after[c].reset_index(drop=True), before[c].reset_index(drop=True)
        both_na = a.isna() & b.isna()
        try:
            diff = ~(a.astype(str) == b.astype(str)) & ~both_na
        except Exception:  # noqa: BLE001
            diff = ~both_na
        n += int(diff.sum())
    return n


# ---------------------------------------------------------------- operations
def fill_missing(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    cols = _cols(df, p)
    strategy = p.get("strategy", "constant")
    out = df.copy()
    if strategy == "drop_rows":
        out = out.dropna(subset=cols).reset_index(drop=True)
        return out, f"Removed rows with missing values in {', '.join(cols)}"
    for c in cols:
        s = out[c]
        if strategy in ("mean", "median"):
            if not pd.api.types.is_numeric_dtype(s):
                raise CleaningError(f"'{strategy}' requires a numeric column; '{c}' is not numeric")
            out[c] = s.fillna(s.mean() if strategy == "mean" else s.median())
        elif strategy == "mode":
            m = s.mode(dropna=True)
            if not m.empty:
                out[c] = s.fillna(m.iloc[0])
        elif strategy == "constant":
            if "value" not in p:
                raise CleaningError("'value' is required for constant fill")
            val = p["value"]
            if pd.api.types.is_numeric_dtype(s):
                try:
                    val = float(val)
                except (TypeError, ValueError):
                    raise CleaningError(f"Value must be numeric for column '{c}'") from None
            elif pd.api.types.is_datetime64_any_dtype(s):
                val = pd.to_datetime(val, errors="raise")
            out[c] = s.fillna(val)
        elif strategy == "ffill":
            out[c] = s.ffill()
        elif strategy == "bfill":
            out[c] = s.bfill()
        else:
            raise CleaningError(f"Unknown strategy '{strategy}'")
    return out, f"Filled missing values in {', '.join(cols)} using {strategy}"


def drop_duplicates(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    subset = p.get("subset") or None
    if subset:
        _require_cols(df, subset)
    keep = p.get("keep", "first")
    if keep not in ("first", "last"):
        raise CleaningError("keep must be 'first' or 'last'")
    out = df.drop_duplicates(subset=subset, keep=keep).reset_index(drop=True)
    scope = f"on {', '.join(subset)}" if subset else "across all columns"
    return out, f"Removed {len(df) - len(out)} duplicate rows {scope} (kept {keep})"


def rename_columns(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    mapping: dict = p.get("mapping") or {}
    if not mapping:
        raise CleaningError("'mapping' is required")
    _require_cols(df, list(mapping))
    new_names = [mapping.get(c, c) for c in df.columns]
    if any(not str(n).strip() for n in new_names):
        raise CleaningError("Column names cannot be empty")
    if len(set(new_names)) != len(new_names):
        raise CleaningError("Renaming would create duplicate column names")
    out = df.rename(columns={k: str(v).strip() for k, v in mapping.items()})
    return out, "Renamed " + ", ".join(f"'{k}' → '{v}'" for k, v in mapping.items())


def convert_type(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    c = p.get("column")
    _require_cols(df, [c])
    to = p.get("to")
    out = df.copy()
    s = out[c]
    before_nulls = int(s.isna().sum())
    if to in ("numeric", "float"):
        out[c] = pd.to_numeric(s.astype(str).str.replace(r"[,$€£₹\s]", "", regex=True).replace({"nan": None, "None": None}), errors="coerce")
    elif to == "integer":
        out[c] = pd.to_numeric(s, errors="coerce").round().astype("Int64")
    elif to == "text":
        out[c] = s.map(lambda v: None if pd.isna(v) else str(v))
    elif to == "date":
        out[c] = pd.to_datetime(s, errors="coerce", format="mixed", dayfirst=bool(p.get("dayfirst", False)))
    elif to == "boolean":
        truthy = {"true", "yes", "y", "1", "t"}
        falsy = {"false", "no", "n", "0", "f"}
        out[c] = s.map(lambda v: None if pd.isna(v) else (True if str(v).strip().lower() in truthy else
                                                           False if str(v).strip().lower() in falsy else None)).astype("boolean")
    else:
        raise CleaningError("to must be one of numeric, integer, text, date, boolean")
    failed = int(out[c].isna().sum()) - before_nulls
    msg = f"Converted '{c}' to {to}"
    if failed > 0:
        msg += f" ({failed} values could not be converted and became empty)"
    return out, msg


def normalize_dates(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    cols = _cols(df, p)
    out = df.copy()
    for c in cols:
        out[c] = pd.to_datetime(out[c], errors="coerce", format="mixed", dayfirst=bool(p.get("dayfirst", False)))
        if p.get("granularity") in ("day", "month"):
            out[c] = out[c].dt.to_period("M").dt.to_timestamp() if p["granularity"] == "month" else out[c].dt.normalize()
    return out, f"Normalized dates in {', '.join(cols)}"


def standardize_text(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    cols = _cols(df, p)
    case = p.get("case", "none")
    out = df.copy()
    for c in cols:
        if not is_text(out[c]):
            continue
        s = out[c].map(lambda v: v if pd.isna(v) else re.sub(r"\s+", " ", str(v)).strip())
        if case == "lower":
            s = s.str.lower()
        elif case == "upper":
            s = s.str.upper()
        elif case == "title":
            s = s.str.title()
        out[c] = s
    return out, f"Standardized text in {', '.join(cols)} (case: {case}, whitespace collapsed)"


def trim_whitespace(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    cols = [c for c in _cols(df, p, default_all=True) if is_text(df[c])]
    out = df.copy()
    for c in cols:
        out[c] = out[c].map(lambda v: v.strip() if isinstance(v, str) else v)
    return out, f"Trimmed whitespace in {len(cols)} text column(s)"


def replace_values(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    c = p.get("column")
    _require_cols(df, [c])
    mapping = p.get("mapping") or {}
    if not mapping:
        raise CleaningError("'mapping' is required")
    out = df.copy()
    to_null = [k for k, v in mapping.items() if v is None or v == ""]
    s = out[c].astype(object)
    s = s.map(lambda v: None if (not pd.isna(v) and str(v) in to_null) else mapping.get(str(v), v) if not pd.isna(v) else v)
    if pd.api.types.is_numeric_dtype(df[c]):
        s = pd.to_numeric(s, errors="coerce")
    out[c] = s
    return out, f"Replaced {len(mapping)} value(s) in '{c}'"


_OPS: dict[str, Callable[[pd.Series, Any], pd.Series]] = {
    "eq": lambda s, v: s.astype(str) == str(v),
    "neq": lambda s, v: s.astype(str) != str(v),
    "gt": lambda s, v: pd.to_numeric(s, errors="coerce") > float(v),
    "gte": lambda s, v: pd.to_numeric(s, errors="coerce") >= float(v),
    "lt": lambda s, v: pd.to_numeric(s, errors="coerce") < float(v),
    "lte": lambda s, v: pd.to_numeric(s, errors="coerce") <= float(v),
    "contains": lambda s, v: s.astype(str).str.contains(str(v), case=False, regex=False),
    "is_null": lambda s, v: s.isna(),
    "not_null": lambda s, v: s.notna(),
    "in": lambda s, v: s.astype(str).isin([str(x) for x in (v or [])]),
}


def row_mask(df: pd.DataFrame, conditions: list[dict]) -> pd.Series:
    mask = pd.Series(True, index=df.index)
    for cond in conditions:
        c, op = cond.get("column"), cond.get("op")
        _require_cols(df, [c])
        if op not in _OPS:
            raise CleaningError(f"Unknown operator '{op}'")
        try:
            m = _OPS[op](df[c], cond.get("value"))
        except (TypeError, ValueError):
            raise CleaningError(f"Invalid value for operator '{op}' on '{c}'") from None
        mask &= m.fillna(False)
    return mask


def filter_rows(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    conds = p.get("conditions") or []
    if not conds:
        raise CleaningError("'conditions' is required")
    mode = p.get("mode", "keep")
    mask = row_mask(df, conds)
    out = (df[mask] if mode == "keep" else df[~mask]).reset_index(drop=True)
    return out, f"{'Kept' if mode == 'keep' else 'Removed'} rows matching {len(conds)} condition(s); {len(df) - len(out)} rows removed"


def drop_columns(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    cols = _cols(df, p)
    if len(cols) >= len(df.columns):
        raise CleaningError("Cannot remove every column")
    return df.drop(columns=cols), f"Removed column(s): {', '.join(cols)}"


def outlier_mask(s: pd.Series, method: str = "iqr", threshold: float | None = None) -> tuple[pd.Series, float, float]:
    x = pd.to_numeric(s, errors="coerce")
    if method == "zscore":
        t = threshold or 3.0
        mu, sd = x.mean(), x.std()
        lo, hi = (mu - t * sd, mu + t * sd) if sd and not np.isnan(sd) else (x.min(), x.max())
    else:
        t = threshold or 1.5
        q1, q3 = x.quantile(0.25), x.quantile(0.75)
        iqr = q3 - q1
        lo, hi = q1 - t * iqr, q3 + t * iqr
    return ((x < lo) | (x > hi)).fillna(False), float(lo), float(hi)


def handle_outliers(df: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, str]:
    c = p.get("column")
    _require_cols(df, [c])
    if not pd.api.types.is_numeric_dtype(df[c]):
        raise CleaningError(f"'{c}' is not numeric")
    action = p.get("action", "flag")
    mask, lo, hi = outlier_mask(df[c], p.get("method", "iqr"), p.get("threshold"))
    out = df.copy()
    n = int(mask.sum())
    if action == "flag":
        out[f"{c}_is_outlier"] = mask
        return out, f"Flagged {n} outliers in '{c}' (bounds {lo:,.2f} – {hi:,.2f}) in new column '{c}_is_outlier'"
    if action == "cap":
        out[c] = out[c].clip(lower=lo, upper=hi)
        return out, f"Capped {n} outliers in '{c}' to [{lo:,.2f}, {hi:,.2f}]"
    if action == "remove":
        out = out[~mask].reset_index(drop=True)
        return out, f"Removed {n} outlier rows based on '{c}'"
    raise CleaningError("action must be flag, cap or remove")


OPERATIONS: dict[str, Callable[[pd.DataFrame, dict], tuple[pd.DataFrame, str]]] = {
    "fill_missing": fill_missing,
    "drop_duplicates": drop_duplicates,
    "rename_columns": rename_columns,
    "convert_type": convert_type,
    "normalize_dates": normalize_dates,
    "standardize_text": standardize_text,
    "trim_whitespace": trim_whitespace,
    "replace_values": replace_values,
    "filter_rows": filter_rows,
    "drop_columns": drop_columns,
    "handle_outliers": handle_outliers,
}


def apply(df: pd.DataFrame, operation: str, params: dict) -> tuple[pd.DataFrame, dict]:
    if operation not in OPERATIONS:
        raise CleaningError(f"Unknown operation '{operation}'")
    out, message = OPERATIONS[operation](df, params or {})
    return out, {
        "rows_before": int(len(df)),
        "rows_after": int(len(out)),
        "columns_before": int(df.shape[1]),
        "columns_after": int(out.shape[1]),
        "cells_changed": _cells_changed(df, out),
        "summary": message,
    }


# ---------------------------------------------------------------- issue detection
def detect_issues(df: pd.DataFrame) -> list[dict]:
    """Suggest cleaning actions. Suggestions only – nothing is applied automatically."""
    issues: list[dict] = []
    n = len(df)
    dups = int(df.astype(str).duplicated().sum()) if n else 0
    if dups:
        issues.append({"type": "duplicates", "severity": "medium", "column": None,
                       "message": f"{dups} fully duplicated rows",
                       "suggestion": {"operation": "drop_duplicates", "params": {"keep": "first"}}})
    for c in df.columns:
        s = df[c]
        nulls = int(s.isna().sum())
        if nulls:
            numeric = pd.api.types.is_numeric_dtype(s)
            issues.append({"type": "missing", "severity": "high" if nulls / n > 0.2 else "low", "column": c,
                           "message": f"{nulls} missing values ({100 * nulls / n:.1f}%)",
                           "suggestion": {"operation": "fill_missing",
                                          "params": {"columns": [c], "strategy": "median" if numeric else "mode"}}})
        if is_text(s):
            nn = s.dropna().astype(str)
            ws = int((nn != nn.str.strip()).sum())
            if ws:
                issues.append({"type": "whitespace", "severity": "low", "column": c,
                               "message": f"{ws} values with leading/trailing whitespace",
                               "suggestion": {"operation": "trim_whitespace", "params": {"columns": [c]}}})
            if 0 < nn.nunique() <= 200:
                variants = nn.str.strip().str.lower().nunique()
                if variants < nn.str.strip().nunique():
                    issues.append({"type": "inconsistent_case", "severity": "medium", "column": c,
                                   "message": f"Inconsistent capitalisation ({nn.str.strip().nunique()} spellings for {variants} values)",
                                   "suggestion": {"operation": "standardize_text", "params": {"columns": [c], "case": "title"}}})
            num = pd.to_numeric(nn.str.replace(r"[,$€£₹\s]", "", regex=True), errors="coerce")
            ratio = num.notna().mean() if len(nn) else 0
            if 0.6 <= ratio < 0.98:
                bad = nn[num.isna()].value_counts().head(5).index.tolist()
                issues.append({"type": "invalid_values", "severity": "medium", "column": c,
                               "message": f"Mostly numeric column with non-numeric values, e.g. {bad}",
                               "suggestion": {"operation": "convert_type", "params": {"column": c, "to": "numeric"}}})
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            if re.search(r"sales|revenue|qty|quantity|price|amount", c, re.I):
                neg = int((s < 0).sum())
                if neg:
                    issues.append({"type": "invalid_values", "severity": "medium", "column": c,
                                   "message": f"{neg} negative values (could be returns – review before removing)",
                                   "suggestion": {"operation": "filter_rows",
                                                  "params": {"conditions": [{"column": c, "op": "lt", "value": 0}], "mode": "remove"}}})
            mask, lo, hi = outlier_mask(s)
            k = int(mask.sum())
            if k and k < 0.1 * n:
                issues.append({"type": "outliers", "severity": "low", "column": c,
                               "message": f"{k} potential outliers outside [{lo:,.2f}, {hi:,.2f}] – investigate, do not remove blindly",
                               "suggestion": {"operation": "handle_outliers", "params": {"column": c, "action": "flag"}}})
        if pd.api.types.is_datetime64_any_dtype(s):
            future = int((s > pd.Timestamp.now() + pd.Timedelta(days=1)).sum())
            if future:
                issues.append({"type": "invalid_values", "severity": "medium", "column": c,
                               "message": f"{future} dates are in the future", "suggestion": None})
    return issues
