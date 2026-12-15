import pandas as pd
import pytest

from app.ai import sandbox
from app.ai.sql_guard import SQLValidationError, validate

ALLOWED = {"sales": {"Region", "Sales"}, "expenses": {"Department", "Amount"}}
DF = {"sales": pd.DataFrame({"Region": ["N", "S", "N"], "Sales": [1.0, 2.0, 3.0]})}


@pytest.mark.parametrize("sql", [
    "SELECT Region, SUM(Sales) FROM sales GROUP BY Region",
    "WITH t AS (SELECT * FROM sales) SELECT COUNT(*) FROM t",
    "SELECT Region FROM sales UNION ALL SELECT Department FROM expenses",
    "select * from SALES where Region = 'N' order by Sales desc",
])
def test_valid_selects(sql):
    v = validate(sql, ALLOWED, row_limit=50)
    assert v.limited_sql.endswith("LIMIT 50")


@pytest.mark.parametrize("sql,fragment", [
    ("DROP TABLE sales", "SELECT"),
    ("DELETE FROM sales", "SELECT"),
    ("UPDATE sales SET Sales = 0", "SELECT"),
    ("INSERT INTO sales VALUES ('x', 1)", "SELECT"),
    ("CREATE TABLE x AS SELECT * FROM sales", "SELECT"),
    ("SELECT 1 FROM sales; DROP TABLE sales", "one SQL statement"),
    ("SELECT * FROM users", "not available"),
    ("SELECT * FROM main.sales", "qualified"),
    ("SELECT * FROM read_csv('C:/secrets.csv')", ""),
    ("SELECT * FROM read_parquet('/etc/passwd')", ""),
    ("SELECT getenv('SECRET_KEY') FROM sales", "not allowed"),
    ("SELECT current_setting('memory_limit') FROM sales", "not allowed"),
    ("SELECT * FROM duckdb_settings()", ""),
    ("PRAGMA database_list", ""),
    ("ATTACH 'x.db' AS x", ""),
    ("COPY sales TO 'out.csv'", ""),
    ("INSTALL httpfs", ""),
    ("SET enable_external_access = true", ""),
    ("", "Empty"),
    ("SELECT FROM WHERE", ""),
    ("SELECT * FROM sales WHERE Region IN (SELECT email FROM users)", "not available"),
])
def test_rejected(sql, fragment):
    with pytest.raises(SQLValidationError) as e:
        validate(sql, ALLOWED)
    assert fragment.lower() in str(e.value).lower()


def test_column_level_restriction():
    with pytest.raises(SQLValidationError):
        validate("SELECT Sales FROM sales", ALLOWED, blocked_columns={"sales": {"Sales"}})


def test_sandbox_executes_and_limits():
    v = validate("SELECT Region, SUM(Sales) AS total FROM sales GROUP BY Region ORDER BY total DESC", ALLOWED, row_limit=1)
    res = sandbox.execute(v.limited_sql, DF, row_limit=1)
    assert res["rows"] == [{"Region": "N", "total": 4.0}]


def test_sandbox_blocks_file_access_even_if_guard_bypassed():
    with pytest.raises(sandbox.SandboxError):
        sandbox.execute("SELECT * FROM read_csv('pyproject.toml')", DF)


def test_sandbox_cannot_see_python_variables():
    secret_frame = pd.DataFrame({"pw": ["hunter2"]})  # noqa: F841 – would be visible via replacement scan
    with pytest.raises(sandbox.SandboxError):
        sandbox.execute("SELECT * FROM secret_frame", DF)


def test_sandbox_timeout():
    big = {"sales": pd.DataFrame({"Region": ["x"] * 3000, "Sales": range(3000)})}
    with pytest.raises(sandbox.SandboxError, match="time limit"):
        sandbox.execute("SELECT COUNT(*) FROM sales a, sales b, sales c WHERE a.Sales + b.Sales > c.Sales", big, timeout_s=0.5)
