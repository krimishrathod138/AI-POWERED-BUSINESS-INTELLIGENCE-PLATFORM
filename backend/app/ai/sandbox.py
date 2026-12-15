"""Read-only, isolated DuckDB execution for validated SQL.

Each query gets a fresh in-memory DuckDB with *only* the allowlisted tables copied in.
External access (files, HTTP, extensions) is disabled and the configuration is locked
before the untrusted query runs. A timer interrupts long-running queries.
"""
from __future__ import annotations

import threading
import time

import duckdb
import pandas as pd

from app.analytics.profiler import json_safe


class SandboxError(RuntimeError):
    pass


def execute(sql: str, tables: dict[str, pd.DataFrame], timeout_s: float = 10.0, row_limit: int = 1000) -> dict:
    con = duckdb.connect(":memory:", config={"threads": 2, "memory_limit": "1GB"})
    try:
        for name, df in tables.items():
            con.register("_src", df)
            con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM _src')
            con.unregister("_src")
        for stmt in ("SET enable_external_access = false", "SET autoload_known_extensions = false",
                     "SET autoinstall_known_extensions = false", "SET lock_configuration = true"):
            con.execute(stmt)
        try:
            con.execute("SET python_enable_replacements = false")
        except duckdb.Error:
            pass  # setting already locked or unsupported – external access is disabled regardless

        timer = threading.Timer(timeout_s, con.interrupt)
        start = time.perf_counter()
        timer.start()
        try:
            cur = con.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchmany(row_limit + 1)
        except duckdb.InterruptException:
            raise SandboxError(f"Query exceeded the {timeout_s:.0f}s time limit") from None
        except duckdb.Error as e:
            raise SandboxError(f"Query failed: {str(e).splitlines()[0][:300]}") from None
        finally:
            timer.cancel()
        truncated = len(rows) > row_limit
        rows = rows[:row_limit]
        return {
            "columns": cols,
            "rows": [{c: json_safe(v) for c, v in zip(cols, r)} for r in rows],
            "row_count": len(rows),
            "truncated": truncated,
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 1),
        }
    finally:
        con.close()
