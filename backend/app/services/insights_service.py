from __future__ import annotations

from sqlalchemy.orm import Session

from app.analytics import insights as ins
from app.analytics import kpis
from app.services import analytics_service, dataset_service


def workspace_insights(db: Session, workspace_id: str) -> dict:
    ov = analytics_service.overview(db, workspace_id)
    out: list[dict] = []
    if ov.get("sales"):
        sd = ov["sales_dataset"]
        out += ins.sales_insights(ov["sales"], sd)
        out += ins.seasonality_insight(ov["sales"].get("monthly", []), sd)
        ds, _, df = dataset_service.ready_dataset(db, workspace_id, sd["id"])
        roles = kpis.roles_of(ds.metric_config)
        out += ins.regional_trend_insights(df, roles, sd)
        out += ins.correlation_insights(df.drop(columns=[c for c in df.columns if c.lower().endswith("_id")], errors="ignore"), sd)
    if ov.get("expenses") and ov["expenses"].get("available"):
        out += ins.expense_insights(ov["expenses"], ov["expense_dataset"])
    out += ins.net_profit_insight(ov.get("net_profit"))
    ranked = ins.rank(out)
    return {"insights": ranked, "counts": {s: sum(1 for i in ranked if i["severity"] == s) for s in ("critical", "warning", "positive", "info")},
            "overview": ov}
