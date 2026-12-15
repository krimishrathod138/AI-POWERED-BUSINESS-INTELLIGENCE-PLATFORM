import json

import pandas as pd
import pytest

from app.ai import providers
from app.ai.service import ungrounded_numbers
from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset

SALES = pd.read_csv(SAMPLE_DIR / "Sales_Sample_3k.csv", parse_dates=["Order_Date"])


@pytest.fixture()
def ws_data(client, user):
    ws = create_workspace(client, user)
    s = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales")
    e = upload_dataset(client, user, ws, SAMPLE_DIR / "Expenses.xlsx", name="Expenses", sheet="Expenses")
    conv = client.post(f"/api/v1/workspaces/{ws}/ai/conversations", headers=user["headers"], json={}).json()
    return ws, s, e, conv


def _ask(client, user, ws, conv, q, ds=None):
    r = client.post(f"/api/v1/workspaces/{ws}/ai/conversations/{conv['id']}/messages", headers=user["headers"],
                    json={"question": q, "dataset_ids": ds})
    assert r.status_code == 200, r.text
    return r.json()["payload"]


def test_fallback_top_product_grounded(client, user, ws_data):
    ws, s, e, conv = ws_data
    p = _ask(client, user, ws, conv, "Which product generates the highest revenue?")
    assert p["engine"] == "deterministic" and p["intent"] == "top_products"
    top = SALES.groupby("Product")["Sales"].sum().sort_values(ascending=False)
    assert top.index[0] in p["answer"]
    assert p["rows"][0]["revenue"] == pytest.approx(top.iloc[0], abs=0.01)
    assert "FROM sales" in p["sql"] and p["chart"]["type"] == "hbar"


def test_fallback_supported_questions(client, user, ws_data):
    ws, s, e, conv = ws_data
    expectations = {
        "Which region performs poorly?": "region",
        "What are my biggest expenses?": "expense_breakdown",
        "What is my monthly revenue growth?": "growth",
        "Which customers contribute the most revenue?": "top_customers",
        "Why is my profit decreasing?": "why_profit",
        "What could be the expected revenue next quarter?": "forecast",
        "What is my total revenue and profit margin?": "summary",
    }
    for q, intent in expectations.items():
        p = _ask(client, user, ws, conv, q)
        assert p.get("intent") == intent, (q, p)
        assert p["rows"], q
        assert p["followups"] is not None
    # biggest expense department is computed from the actual data
    exp = pd.read_excel(SAMPLE_DIR / "Expenses.xlsx", sheet_name="Expenses")
    p = _ask(client, user, ws, conv, "What are my biggest expenses?")
    assert exp.groupby("Department")["Amount"].sum().idxmax() in p["answer"]
    p = _ask(client, user, ws, conv, "Why is my profit decreasing?")
    assert "Marketing" in p["answer"]  # the synthetic marketing surge is detected from data
    p = _ask(client, user, ws, conv, "What could be the expected revenue next quarter?")
    assert "Estimate" in p["answer"] and "MAPE" in p["answer"]


def test_fallback_admits_unknown_question(client, user, ws_data):
    ws, s, e, conv = ws_data
    p = _ask(client, user, ws, conv, "What is the meaning of life?")
    assert p.get("unanswerable") is True and p["rows"] == []


def test_conversation_isolation(client, user, other_user, ws_data):
    ws, s, e, conv = ws_data
    r = client.get(f"/api/v1/workspaces/{ws}/ai/conversations/{conv['id']}", headers=other_user["headers"])
    assert r.status_code == 404


class FakeLLM(providers.Provider):
    name = "fake"
    model = "fake-model"

    def __init__(self, sql, answer):
        self.sql, self.answer_text, self.calls = sql, answer, []

    def available(self):
        return True

    def chat(self, system, user, json_mode=False):
        self.calls.append(user)
        assert "SECRET" not in user and "postgresql" not in user.lower()  # no credentials in prompts
        if "QUESTION:" in user and "RESULT ROWS" in user:
            return json.dumps({"answer": self.answer_text, "followups": ["Next?"]})
        return json.dumps({"plan": ["group by region"], "sql": self.sql, "chart": {"type": "bar", "x": "Region", "y": ["revenue"]}})


@pytest.fixture()
def fake_llm():
    yield lambda sql, ans: providers.set_provider(FakeLLM(sql, ans))
    providers.set_provider(None)


def test_llm_path_executes_validated_sql(client, user, ws_data, fake_llm):
    ws, s, e, conv = ws_data
    north = SALES[SALES.Region == "North"]["Sales"].sum()
    fake_llm('SELECT "Region", SUM("Sales") AS revenue FROM sales GROUP BY "Region" ORDER BY revenue DESC',
             f"North leads with {north:,.2f} in revenue.")
    p = _ask(client, user, ws, conv, "Revenue by region?")
    assert p["engine"] == "llm"
    assert p["warning"] is None
    row = next(r for r in p["rows"] if r["Region"] == "North")
    assert row["revenue"] == pytest.approx(north, abs=0.01)
    assert p["chart"]["x"] == "Region"


def test_llm_hallucinated_numbers_are_replaced(client, user, ws_data, fake_llm):
    ws, s, e, conv = ws_data
    fake_llm('SELECT "Region", SUM("Sales") AS revenue FROM sales GROUP BY "Region"', "Revenue was 987,654,321 in North.")
    p = _ask(client, user, ws, conv, "Revenue by region?")
    assert p["engine"] == "llm" and p["warning"] and "987,654,321" not in p["answer"]


@pytest.mark.parametrize("bad_sql", ["DROP TABLE sales", "SELECT * FROM users", "SELECT * FROM read_csv('/etc/passwd')",
                                     "DELETE FROM sales"])
def test_malicious_llm_sql_falls_back(client, user, ws_data, fake_llm, bad_sql):
    ws, s, e, conv = ws_data
    fake_llm(bad_sql, "ok")
    p = _ask(client, user, ws, conv, "Which product generates the highest revenue?")
    assert p["engine"] == "deterministic"
    assert "rejected" in p["llm_error"]
    assert p["notice"]
    # data still intact
    r = client.get(f"/api/v1/workspaces/{ws}/datasets/{s['id']}", headers=user["headers"])
    assert r.json()["row_count"] == 3000


def test_grounding_checker():
    rows = [{"Region": "North", "revenue": 12345.67}]
    assert ungrounded_numbers("North had 12,345.67 (or about 12,346).", rows, "") == []
    assert len(ungrounded_numbers("North had 99,999.", rows, "")) == 1
    assert ungrounded_numbers("Up 12.5% in 2026.", rows, "") == []  # percentages and years are not checked


def test_ai_status_without_ollama(client, user, ws_data):
    ws, *_ = ws_data
    st = client.get(f"/api/v1/workspaces/{ws}/ai/status", headers=user["headers"]).json()
    assert st["available"] is False and st["supported_questions"]


def test_insights_and_executive_summary(client, user, ws_data):
    ws, *_ = ws_data
    r = client.get(f"/api/v1/workspaces/{ws}/insights", headers=user["headers"]).json()
    cats = {i["category"] for i in r["insights"]}
    assert {"revenue", "products", "customers", "expenses"} <= cats
    for i in r["insights"]:
        assert i["source"] == "statistical" and i["evidence"] and i["suggested_investigation"] and i["severity"]
    es = client.get(f"/api/v1/workspaces/{ws}/ai/executive-summary", headers=user["headers"]).json()
    assert es["summary"]["engine"] == "deterministic" and es["summary"]["facts"]


def test_quote_known_columns():
    from app.ai.service import quote_known_columns
    cols = {"Taxable Amount", "IGST", "Name of the Vendor", "Invoice No. As per Books"}
    assert quote_known_columns("SELECT SUM(Taxable Amount), SUM(IGST) FROM t", cols) == 'SELECT SUM("Taxable Amount"), SUM(IGST) FROM t'
    # already-quoted identifiers and string literals are left alone
    s = """SELECT "Name of the Vendor" FROM t WHERE x = 'Taxable Amount'"""
    assert quote_known_columns(s, cols) == s
    assert quote_known_columns("SELECT Invoice No. As per Books FROM t", cols) == 'SELECT "Invoice No. As per Books" FROM t'
