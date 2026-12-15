"""Reusable analytics engine on DuckDB over pandas DataFrames.

`aggregate()` turns a declarative spec (dimensions, measures, filters, date grain, sort, limit)
into parameterised DuckDB SQL. Identifiers are validated against the frame's columns and quoted;
values are always bound parameters, so user input can never alter the SQL structure.
"""
from __future__ import annotations

import math
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from app.analytics.profiler import json_safe

AGGS = {
    "sum": "SUM({c})", "avg": "AVG({c})", "median": "MEDIAN({c})", "min": "MIN({c})", "max": "MAX({c})",
    "count": "COUNT({c})", "count_distinct": "COUNT(DISTINCT {c})", "std": "STDDEV_SAMP({c})", "var": "VAR_SAMP({c})",
}
GRAINS = ("day", "week", "month", "quarter", "year")
OPS = ("eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains", "is_null", "not_null", "between")


class QueryError(ValueError):
    pass


def qi(name: str) -> str:
    """Quote an identifier for DuckDB."""
    return '"' + str(name).replace('"', '""') + '"'


def safe_div(a, b) -> float | None:
    try:
        if a is None or b is None or b == 0 or (isinstance(b, float) and math.isnan(b)):
            return None
        r = float(a) / float(b)
        return None if math.isnan(r) or math.isinf(r) else r
    except (TypeError, ValueError):
        return None


def pct_change(cur, prev) -> float | None:
    r = safe_div(None if cur is None or prev is None else cur - prev, abs(prev) if prev else None)
    return None if r is None else r * 100


def run_sql(df: pd.DataFrame, sql: str, params: list | None = None, table: str = "data") -> pd.DataFrame:
    con = duckdb.connect(":memory:")
    try:
        con.register(table, df)
        return con.execute(sql, params or []).df()
    finally:
        con.close()


def _col(df: pd.DataFrame, name: str) -> str:
    if name not in df.columns:
        raise QueryError(f"Unknown column '{name}'")
    return qi(name)


def build_where(df: pd.DataFrame, filters: list[dict], date_range: dict | None) -> tuple[str, list]:
    clauses, params = [], []
    for f in filters or []:
        c, op, v = _col(df, f.get("column")), f.get("op", "eq"), f.get("value")
        if op not in OPS:
            raise QueryError(f"Unknown operator '{op}'")
        if op not in ("is_null", "not_null") and (v is None or (isinstance(v, str) and not v.strip()) or v == []):
            continue  # a filter row the user hasn't filled in yet must not empty the result
        if op == "is_null":
            clauses.append(f"{c} IS NULL")
        elif op == "not_null":
            clauses.append(f"{c} IS NOT NULL")
        elif op in ("in", "not_in"):
            vals = v if isinstance(v, list) else [v]
            if not vals:
                continue
            ph = ", ".join("?" for _ in vals)
            clauses.append(f"CAST({c} AS VARCHAR) {'NOT ' if op == 'not_in' else ''}IN ({ph})")
            params += [str(x) for x in vals]
        elif op == "contains":
            clauses.append(f"CAST({c} AS VARCHAR) ILIKE ?")
            params.append(f"%{v}%")
        elif op == "between":
            if not isinstance(v, list) or len(v) != 2:
                raise QueryError("between requires [low, high]")
            clauses.append(f"{c} BETWEEN ? AND ?")
            params += v
        else:
            sym = {"eq": "=", "neq": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[op]
            if pd.api.types.is_numeric_dtype(df[f["column"]]) and not isinstance(v, (int, float)):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise QueryError(f"Value for '{f['column']}' must be numeric") from None
            if pd.api.types.is_numeric_dtype(df[f["column"]]) or pd.api.types.is_datetime64_any_dtype(df[f["column"]]):
                clauses.append(f"{c} {sym} ?")
            else:
                clauses.append(f"CAST({c} AS VARCHAR) {sym} ?")
                v = str(v)
            params.append(v)
    if date_range and date_range.get("column"):
        c = _col(df, date_range["column"])
        if date_range.get("start"):
            clauses.append(f"{c} >= CAST(? AS TIMESTAMP)")
            params.append(str(date_range["start"]))
        if date_range.get("end"):
            clauses.append(f"{c} < CAST(? AS TIMESTAMP) + INTERVAL 1 DAY")
            params.append(str(date_range["end"]))
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def aggregate(df: pd.DataFrame, spec: dict) -> dict[str, Any]:
    """spec keys: dimensions[list], date_dimension{column, grain}, measures[{column, agg, alias?}],
    filters[], date_range{column,start,end}, sort{by, desc}, limit."""
    dims: list[str] = spec.get("dimensions") or []
    date_dim = spec.get("date_dimension") or None
    measures: list[dict] = spec.get("measures") or []
    if not measures:
        measures = [{"column": "*", "agg": "count", "alias": "count"}]
    select, group, out_cols = [], [], []
    if date_dim and date_dim.get("column"):
        grain = date_dim.get("grain", "month")
        if grain not in GRAINS:
            raise QueryError(f"Unknown grain '{grain}'")
        c = _col(df, date_dim["column"])
        if not pd.api.types.is_datetime64_any_dtype(df[date_dim["column"]]):
            raise QueryError(f"'{date_dim['column']}' is not a date column")
        select.append(f"DATE_TRUNC('{grain}', {c}) AS period")
        # group by the expression, not the alias: a source column named "Period" would otherwise shadow it
        group.append(f"DATE_TRUNC('{grain}', {c})")
        out_cols.append("period")
    for d in dims:
        c = _col(df, d)
        select.append(f"{c} AS {qi(d)}")
        group.append(qi(d))
        out_cols.append(d)
    for m in measures:
        agg = m.get("agg", "sum")
        if agg not in AGGS:
            raise QueryError(f"Unknown aggregation '{agg}'")
        if m.get("column") in (None, "*"):
            if agg != "count":
                raise QueryError("Only count can be used without a column")
            expr = "COUNT(*)"
            alias = m.get("alias") or "count"
        else:
            col = m["column"]
            c = _col(df, col)
            if agg not in ("count", "count_distinct") and not pd.api.types.is_numeric_dtype(df[col]):
                raise QueryError(f"'{agg}' requires a numeric column; '{col}' is not numeric")
            expr = AGGS[agg].format(c=c)
            alias = m.get("alias") or f"{agg}_{col}"
        select.append(f"{expr} AS {qi(alias)}")
        out_cols.append(alias)
    where, params = build_where(df, spec.get("filters") or [], spec.get("date_range"))
    sql = f"SELECT {', '.join(select)} FROM data{where}"
    if group:
        sql += f" GROUP BY {', '.join(group)}"
    sort = spec.get("sort") or {}
    if sort.get("by"):
        if sort["by"] not in out_cols:
            raise QueryError(f"Cannot sort by '{sort['by']}'")
        by = str(out_cols.index(sort["by"]) + 1)  # ordinal position: immune to alias/column name clashes
        sql += f" ORDER BY {by} {'DESC' if sort.get('desc') else 'ASC'} NULLS LAST"
    elif date_dim and date_dim.get("column"):
        sql += " ORDER BY 1"
    elif group:
        sql += f" ORDER BY {len(group) + 1} DESC NULLS LAST"
    limit = int(spec.get("limit") or 500)
    sql += f" LIMIT {max(1, min(limit, 5000))}"
    res = run_sql(df, sql, params)
    rows = [{k: json_safe(v) for k, v in r.items()} for r in res.to_dict(orient="records")]
    return {"columns": out_cols, "rows": rows, "sql": sql, "row_count": len(rows)}


def describe(df: pd.DataFrame, column: str) -> dict:
    if column not in df.columns:
        raise QueryError(f"Unknown column '{column}'")
    s = pd.to_numeric(df[column], errors="coerce").dropna()
    if s.empty:
        raise QueryError(f"'{column}' has no numeric values")
    pct = {f"p{p}": json_safe(s.quantile(p / 100)) for p in (5, 10, 25, 50, 75, 90, 95, 99)}
    return {
        "column": column, "count": int(s.count()), "sum": json_safe(s.sum()), "mean": json_safe(s.mean()),
        "median": json_safe(s.median()), "min": json_safe(s.min()), "max": json_safe(s.max()),
        "std": json_safe(s.std()), "variance": json_safe(s.var()), "percentiles": pct,
        "skew": json_safe(s.skew()), "missing": int(df[column].isna().sum()),
    }


def correlation(df: pd.DataFrame, columns: list[str] | None = None, min_abs: float = 0.0) -> dict:
    num = [c for c in (columns or df.columns) if c in df.columns and pd.api.types.is_numeric_dtype(df[c])
           and not pd.api.types.is_bool_dtype(df[c]) and df[c].nunique() > 1]
    if len(num) < 2:
        return {"columns": num, "matrix": [], "pairs": []}
    m = df[num].corr(method="pearson")
    pairs = []
    for i, a in enumerate(num):
        for b in num[i + 1:]:
            r = m.loc[a, b]
            if not np.isnan(r) and abs(r) >= min_abs:
                pairs.append({"a": a, "b": b, "r": round(float(r), 4)})
    pairs.sort(key=lambda p: -abs(p["r"]))
    return {"columns": num, "matrix": [[json_safe(round(float(v), 4)) for v in row] for row in m.values], "pairs": pairs}


def distinct_values(df: pd.DataFrame, column: str, limit: int = 200) -> list:
    if column not in df.columns:
        raise QueryError(f"Unknown column '{column}'")
    vc = df[column].dropna().astype(str).value_counts().head(limit)
    return [{"value": k, "count": int(v)} for k, v in vc.items()]
