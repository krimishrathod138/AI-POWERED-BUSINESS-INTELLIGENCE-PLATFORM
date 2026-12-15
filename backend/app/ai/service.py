"""AI Business Analyst orchestration.

LLM path:  schema context → JSON {plan, sql, chart} → sql_guard.validate → sandbox.execute →
           LLM explanation from the returned rows only → numeric grounding check.
Fallback:  deterministic intent engine (app.ai.fallback) when the LLM is unavailable or any step fails.
The response's `engine` field always states which path produced the answer.
"""
from __future__ import annotations

import logging
import re

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.ai import fallback, sandbox
from app.ai.providers import LLMError, get_provider, parse_json
from app.ai.sql_guard import SQLValidationError, validate
from app.analytics import kpis
from app.core.config import get_settings
from app.models import AIConversation, AIMessage, Dataset
from app.services import analytics_service, dataset_service

log = logging.getLogger("insightiq.ai")

SQL_SYSTEM = """You are a senior data analyst writing DuckDB SQL for a business intelligence tool.
Rules:
- Return ONLY a JSON object: {"plan": [short steps], "sql": "<one DuckDB SELECT statement>", "chart": {"type": "bar|hbar|line|pie|table", "x": "<column>", "y": ["<column>"]}}
- Use only the tables and columns listed in the schema. Quote column names with double quotes.
- When the question names a column (e.g. "invoice amount"), use the column with that name, not a similar one.
- SELECT statements only. Never modify data. No file or system functions.
- Use DATE_TRUNC('month', "col") for monthly grouping. Use aliases for aggregates.
- Keep results small (aggregate; use ORDER BY and LIMIT 50 for rankings).
- If the question cannot be answered from the schema, return {"plan": ["explain why"], "sql": null}."""

EXPLAIN_SYSTEM = """You are a business analyst explaining query results to a business owner.
Use ONLY numbers that appear in the provided result rows (you may round them). Never invent numbers, causes or data.
If the result does not answer the question, say so. Be concise (3-6 sentences), mention the key figures, and suggest
one next investigation. Return JSON: {"answer": "<markdown text>", "followups": ["question", "question", "question"]}"""


def _schema_context(dsets: list[fallback.DS]) -> str:
    parts = []
    for d in dsets:
        cols = []
        for c in d.df.columns:
            s = d.df[c]
            role = next((r for r, col in d.roles.items() if col == c), None)
            desc = f'  "{c}" {str(s.dtype)}' + (f" [role: {role}]" if role else "")
            if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
                desc += f" range {s.min():,.2f}..{s.max():,.2f}"
            elif pd.api.types.is_datetime64_any_dtype(s):
                desc += f" from {s.min():%Y-%m-%d} to {s.max():%Y-%m-%d}"
            elif s.nunique() <= 30:
                desc += " values: " + ", ".join(map(str, s.dropna().unique()[:12]))
            cols.append(desc)
        parts.append(f"TABLE {d.table}  -- dataset '{d.name}', {len(d.df):,} rows\n" + "\n".join(cols))
    return "\n\n".join(parts)


def build_context(db: Session, workspace_id: str, dataset_ids: list[str] | None) -> fallback.Context:
    ctx = fallback.Context()
    for ds in analytics_service.ready_datasets(db, workspace_id):
        if dataset_ids and ds.id not in dataset_ids:
            continue
        v = dataset_service.get_version(db, ds)
        ctx.datasets.append(fallback.DS(ds.id, ds.name, ds.table_name, dataset_service.load_df(v), kpis.roles_of(ds.metric_config)))
    return ctx


_NUM = re.compile(r"(?<![\w.])-?\d[\d,]*\.?\d*")


def ungrounded_numbers(text: str, rows: list[dict], question: str) -> list[str]:
    """Numbers (>= 3 significant digits) in the narrative that do not match any result value within 1 %."""
    values: list[float] = []
    for r in rows:
        for v in r.values():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                values.append(float(v))
    total = sum(values)
    values += [total]
    q_nums = {n.replace(",", "") for n in _NUM.findall(question)}
    bad = []
    for tok in _NUM.findall(text):
        raw = tok.replace(",", "").rstrip(".")
        if raw in q_nums or not raw:
            continue
        try:
            x = float(raw)
        except ValueError:
            continue
        if abs(x) < 100 or (1900 <= x <= 2100 and float(x).is_integer()):
            continue  # small numbers, percentages and years are not checked
        if not any(abs(x - v) <= max(0.01 * abs(v), 1.0) for v in values):
            bad.append(tok)
    return bad


def quote_known_columns(sql: str, columns: set[str]) -> str:
    """Small models often write SUM(Taxable Amount); double-quote known column names that need quoting.

    Only exact schema column names are touched, outside existing quotes, and the result still goes through the SQL guard."""
    for col in sorted((c for c in columns if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", c)), key=len, reverse=True):
        parts = re.split(r'("[^"]*"|\'[^\']*\')', sql)  # leave quoted identifiers and string literals alone
        pat = re.compile(r"(?<![\w])" + re.escape(col) + r"(?![\w])")
        sql = "".join(p if i % 2 else pat.sub(lambda _m: f'"{col}"', p) for i, p in enumerate(parts))
    return sql


def _llm_answer(question: str, ctx: fallback.Context, history: list[AIMessage]) -> dict:
    s = get_settings()
    prov = get_provider()
    schema = _schema_context(ctx.datasets)
    convo = "\n".join(f"{m.role}: {m.content[:300]}" for m in history[-6:])
    user = f"SCHEMA:\n{schema}\n\nRECENT CONVERSATION:\n{convo or '(none)'}\n\nQUESTION: {question}"
    allowed = {d.table: set(d.df.columns) for d in ctx.datasets}
    last_err = None
    plan = {}
    for attempt in range(2):
        prompt = user if attempt == 0 else f"{user}\n\nYour previous SQL was rejected: {last_err}. Fix it."
        plan = parse_json(prov.chat(SQL_SYSTEM, prompt, json_mode=True))
        sql = plan.get("sql")
        if not sql:
            raise LLMError("Model could not map the question to SQL")
        sql = quote_known_columns(str(sql), set().union(*allowed.values()) if allowed else set())
        try:
            v = validate(sql, allowed, row_limit=s.query_row_limit)
            result = sandbox.execute(v.limited_sql, {d.table: d.df for d in ctx.datasets if d.table in v.tables},
                                     timeout_s=s.query_timeout_seconds, row_limit=s.query_row_limit)
            break
        except (SQLValidationError, sandbox.SandboxError) as e:
            last_err = str(e)
            log.info("LLM SQL rejected (attempt %s): %s", attempt + 1, last_err)
    else:
        raise LLMError(f"Generated SQL was rejected: {last_err}")
    preview = pd.DataFrame(result["rows"][:50]).to_csv(index=False)
    exp = parse_json(prov.chat(EXPLAIN_SYSTEM, f"QUESTION: {question}\nSQL: {v.sql}\nRESULT ROWS (CSV):\n{preview}", json_mode=True))
    text = str(exp.get("answer") or "").strip()
    warning = None
    bad = ungrounded_numbers(text, result["rows"], question)
    if not text or bad:
        warning = ("The AI narrative contained figures that could not be verified against the query result "
                   f"({', '.join(bad[:5])}); a verified summary is shown instead.") if bad else None
        text = _template_summary(question, result)
    chart = plan.get("chart") if isinstance(plan.get("chart"), dict) else None
    if chart and (chart.get("x") not in result["columns"] or not all(y in result["columns"] for y in chart.get("y") or [])):
        chart = None
    used = [d for d in ctx.datasets if d.table in v.tables]
    return {
        "engine": "llm", "model": getattr(prov, "model", None), "answer": text, "plan": plan.get("plan") or [],
        "calculation": "See SQL – executed read-only in an isolated DuckDB sandbox", "sql": v.sql,
        "columns": result["columns"], "rows": result["rows"][:100], "truncated": result["truncated"],
        "chart": chart, "followups": [str(f) for f in (exp.get("followups") or [])][:3],
        "datasets": [{"id": d.id, "name": d.name, "table": d.table} for d in used], "warning": warning,
    }


def _template_summary(question: str, result: dict) -> str:
    rows, cols = result["rows"], result["columns"]
    if not rows:
        return "The query returned no rows, so I can't answer this from the selected data."
    if len(rows) == 1:
        return "Result: " + ", ".join(f"**{c}** = {rows[0][c]:,.2f}" if isinstance(rows[0][c], (int, float)) else f"**{c}** = {rows[0][c]}" for c in cols)
    first = rows[0]
    return (f"The query returned {len(rows)} rows. The first row is " +
            ", ".join(f"{c}: {first[c]:,.2f}" if isinstance(first[c], (int, float)) else f"{c}: {first[c]}" for c in cols) + ".")


def ask(db: Session, workspace_id: str, conv: AIConversation, question: str, dataset_ids: list[str] | None) -> AIMessage:
    ctx = build_context(db, workspace_id, dataset_ids or conv.dataset_ids or None)
    prov = get_provider()
    history = list(conv.messages)
    db.add(AIMessage(conversation_id=conv.id, role="user", content=question))
    payload: dict
    llm_error = None
    llm_ok = bool(ctx.datasets) and prov.available()
    engine_first = get_settings().ai_routing == "engine_first"
    pre = fallback.answer(ctx, question) if (engine_first or not llm_ok) else None
    if pre is not None and (not pre.get("unanswerable") or not llm_ok):
        payload = pre
    else:
        try:
            payload = _llm_answer(question, ctx, history)
        except (LLMError, Exception) as e:  # noqa: BLE001 – any LLM failure falls back to the deterministic engine
            llm_error = str(e)[:300]
            log.warning("LLM path failed, using fallback: %s", llm_error)
            payload = pre or fallback.answer(ctx, question)
    if llm_error:
        payload["llm_error"] = llm_error
        payload["notice"] = "The AI model could not answer this reliably; the deterministic analytics engine was used instead."
    elif payload["engine"] == "deterministic":
        payload["notice"] = ("Answered instantly by the built-in analytics engine." if llm_ok
                             else "Answered by the deterministic analytics engine (AI model not available).")
    # drop large non-serialisable extras
    payload.pop("forecast", None)
    msg = AIMessage(conversation_id=conv.id, role="assistant", content=payload["answer"], payload=payload)
    db.add(msg)
    if conv.title == "New conversation":
        conv.title = question[:80]
    if dataset_ids:
        conv.dataset_ids = dataset_ids
    db.commit()
    return msg


def get_conversation(db: Session, workspace_id: str, user_id: str, conv_id: str) -> AIConversation:
    c = db.get(AIConversation, conv_id)
    if c is None or c.workspace_id != workspace_id or c.user_id != user_id:
        raise HTTPException(404, "Conversation not found")
    return c


def executive_summary(db: Session, workspace_id: str, insights: list[dict], overview: dict) -> dict:
    """Facts (statistical) + optional AI narrative, clearly separated."""
    facts = []
    s = (overview.get("sales") or {}).get("totals") or {}
    if s.get("revenue") is not None:
        facts.append(f"Total revenue {s['revenue']:,.0f}" + (f", gross margin {s['gross_margin_pct']:.1f}%" if s.get("gross_margin_pct") is not None else ""))
    g = ((overview.get("sales") or {}).get("growth") or {}).get("revenue") or {}
    if g.get("mom") is not None:
        facts.append(f"Revenue {g['period']}: {g['mom']:+.1f}% MoM" + (f", {g['yoy']:+.1f}% YoY" if g.get("yoy") is not None else ""))
    np_ = overview.get("net_profit") or {}
    if np_.get("available"):
        facts.append(f"Net operating profit {np_['net_profit']:,.0f} ({np_['net_margin_pct']:.1f}% margin) over {np_['months']} months")
    ex = overview.get("expenses") or {}
    e = ex.get("totals") or {}
    if e.get("expenses") is not None:
        facts.append(f"Total {'operating expenses' if overview.get('sales') else 'spend'} {e['expenses']:,.0f} across {e.get('records', 0):,} transactions"
                     + (f" with {e['vendors']:,} vendors" if e.get("vendors") else ""))
        eg = (ex.get("growth") or {}).get("expenses") or {}
        if eg.get("mom") is not None:
            facts.append(f"Spend {eg['period']}: {eg['mom']:+.1f}% MoM" + (f", {eg['yoy']:+.1f}% YoY" if eg.get("yoy") is not None else ""))
        for key, label in (("categories", "Largest expense category"), ("departments", "Largest cost centre")):
            if ex.get(key):
                c = ex[key][0]
                facts.append(f"{label}: {c['name']} ({c['share_pct']:.1f}% of spend)")
        if ex.get("vendors"):
            v = ex["vendors"][0]
            facts.append(f"Largest vendor: {v['name']} ({v['share_pct']:.1f}% of spend)")
    facts += [i["title"] for i in insights[:8]]
    out = {"facts": facts, "ai_narrative": None, "engine": "deterministic"}
    prov = get_provider()
    # with a small/slow local model (engine_first routing) the template narrative is used so the page loads instantly
    if facts and prov.available() and get_settings().ai_routing != "engine_first":
        try:
            res = parse_json(prov.chat(
                "You write executive summaries. Use ONLY the facts provided; do not add numbers. Return JSON {\"summary\": \"3-5 sentence markdown\", \"risks\": [..], \"actions\": [..]}",
                "FACTS:\n- " + "\n- ".join(facts), json_mode=True))
            text = str(res.get("summary", ""))
            fact_rows = [{"v": float(n.replace(",", ""))} for f in facts for n in _NUM.findall(f) if n.replace(",", "").replace(".", "").lstrip("-").isdigit()]
            if text and not ungrounded_numbers(text, fact_rows, ""):
                out.update(ai_narrative=text, risks=res.get("risks", [])[:5], actions=res.get("actions", [])[:5], engine="llm")
        except Exception as e:  # noqa: BLE001
            log.warning("Executive summary LLM failed: %s", e)
    if out["ai_narrative"] is None:
        crit = [i for i in insights if i["severity"] in ("critical", "warning")]
        pos = [i for i in insights if i["severity"] == "positive"]
        text = ". ".join(f.rstrip(".") for f in facts[:3]) + "."
        if crit:
            text += " Areas needing attention: " + "; ".join(i["title"] for i in crit[:3]) + "."
        if pos:
            text += " Positive signals: " + "; ".join(i["title"] for i in pos[:2]) + "."
        out["summary"] = text
        out["risks"] = [i["title"] for i in crit[:5]]
        out["actions"] = [i["suggested_investigation"] for i in crit[:5]]
    return out
