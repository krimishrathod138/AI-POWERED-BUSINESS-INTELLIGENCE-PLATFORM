"""Validation of model-generated SQL. Nothing reaches DuckDB unless it passes every check here.

Rules:
  * exactly one statement, parsed by sqlglot (DuckDB dialect) – unparsable SQL is rejected
  * root must be a SELECT (optionally with CTEs / UNION of SELECTs)
  * no DDL/DML/transaction/pragma/set/copy/attach/install/load nodes anywhere in the tree
  * every referenced table must be an allowlisted workspace table (or a CTE defined in the query)
  * no catalog/schema-qualified tables, no table functions, no file/network/system functions
  * optional column-level deny list
  * a row LIMIT is always enforced by wrapping the query
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

FORBIDDEN_NODES = tuple(
    getattr(exp, n) for n in (
        "Insert", "Update", "Delete", "Merge", "Drop", "Create", "Alter", "AlterColumn", "Command", "Pragma", "Set",
        "Copy", "Attach", "Detach", "Transaction", "Commit", "Rollback", "Use", "LoadData", "Grant", "Revoke",
        "Install", "Load", "Export", "Describe", "Summarize", "TruncateTable", "Kill", "Cache", "Uncache", "Refresh",
    ) if hasattr(exp, n)
)

FORBIDDEN_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "parquet_scan", "read_json", "read_json_auto", "read_json_objects",
    "read_ndjson", "read_text", "read_blob", "read_xlsx", "glob", "sniff_csv", "parquet_metadata", "parquet_schema",
    "query", "query_table", "getenv", "current_setting", "duckdb_settings", "duckdb_extensions", "duckdb_secrets",
    "duckdb_databases", "duckdb_tables", "duckdb_columns", "duckdb_functions", "pragma_database_list", "system",
    "sqlite_scan", "postgres_scan", "postgres_query", "mysql_scan", "iceberg_scan", "delta_scan", "http_get",
    "load_extension", "install_extension", "pg_read_file", "pg_ls_dir", "lo_import", "copy_from", "write_csv",
}


class SQLValidationError(ValueError):
    pass


@dataclass
class ValidatedSQL:
    sql: str          # the validated query, as parsed and re-rendered
    limited_sql: str  # the query wrapped with an enforced LIMIT
    tables: list[str]


def _func_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.this).lower()
    return (node.sql_name() if hasattr(node, "sql_name") else node.key).lower()


def validate(sql: str, allowed_tables: dict[str, set[str]], row_limit: int = 1000,
             blocked_columns: dict[str, set[str]] | None = None) -> ValidatedSQL:
    if not sql or not sql.strip():
        raise SQLValidationError("Empty query")
    if len(sql) > 10_000:
        raise SQLValidationError("Query too long")
    try:
        statements = [s for s in sqlglot.parse(sql.strip().rstrip(";"), read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise SQLValidationError(f"Could not parse SQL: {str(e).splitlines()[0]}") from None
    if len(statements) != 1:
        raise SQLValidationError("Exactly one SQL statement is allowed")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise SQLValidationError(f"Only SELECT queries are allowed (got {tree.key.upper()})")

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise SQLValidationError(f"Forbidden operation: {node.key.upper()}")
        if isinstance(node, exp.Func):
            name = _func_name(node)
            if name in FORBIDDEN_FUNCTIONS or name.startswith(("read_", "pg_", "duckdb_", "pragma_")):
                raise SQLValidationError(f"Function '{name}' is not allowed")
        if isinstance(node, exp.Into):
            raise SQLValidationError("SELECT INTO is not allowed")

    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    allowed_lower = {t.lower(): t for t in allowed_tables}
    used: list[str] = []
    for t in tree.find_all(exp.Table):
        if t.args.get("db") or t.args.get("catalog"):
            raise SQLValidationError("Schema- or catalog-qualified tables are not allowed")
        if not isinstance(t.this, exp.Identifier):
            raise SQLValidationError("Table functions are not allowed")
        name = t.name.lower()
        if name in cte_names:
            continue
        if name not in allowed_lower:
            raise SQLValidationError(f"Table '{t.name}' is not available in this workspace")
        used.append(allowed_lower[name])
    if not used:
        raise SQLValidationError("Query must read from at least one dataset table")

    if blocked_columns:
        blocked = {c.lower() for cols in blocked_columns.values() for c in cols}
        for col in tree.find_all(exp.Column):
            if col.name.lower() in blocked:
                raise SQLValidationError(f"Column '{col.name}' is restricted")

    clean = tree.sql(dialect="duckdb")
    limited = f"SELECT * FROM ({clean}) AS _q LIMIT {int(row_limit)}"
    return ValidatedSQL(sql=clean, limited_sql=limited, tables=sorted(set(used)))
