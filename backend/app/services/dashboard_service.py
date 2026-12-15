from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.engine import QueryError, aggregate
from app.models import Dashboard, DashboardWidget, Dataset, User
from app.schemas.analytics import DashboardIn, DashboardOut, WidgetOut
from app.services import audit_service, dataset_service


def to_out(d: Dashboard, with_widgets: bool = True) -> DashboardOut:
    widgets = [
        WidgetOut(id=w.id, dataset_id=w.dataset_id, title=w.title, chart_type=w.chart_type, config=w.config,
                  position=w.position, width=w.width)
        for w in d.widgets
    ] if with_widgets else []
    return DashboardOut(id=d.id, workspace_id=d.workspace_id, name=d.name, description=d.description, filters=d.filters,
                        created_at=d.created_at, updated_at=d.updated_at, widget_count=len(d.widgets), widgets=widgets)


def get(db: Session, workspace_id: str, dashboard_id: str) -> Dashboard:
    d = db.get(Dashboard, dashboard_id)
    if d is None or d.workspace_id != workspace_id:
        raise HTTPException(404, "Dashboard not found")
    return d


def _validate_datasets(db: Session, workspace_id: str, body: DashboardIn) -> None:
    ids = {w.dataset_id for w in body.widgets}
    if not ids:
        return
    found = set(db.scalars(select(Dataset.id).where(Dataset.workspace_id == workspace_id, Dataset.id.in_(ids))))
    if ids - found:
        raise HTTPException(422, "One or more widgets reference a dataset outside this workspace")


def _set_widgets(d: Dashboard, body: DashboardIn) -> None:
    d.widgets.clear()
    for i, w in enumerate(body.widgets):
        cfg = w.config.model_dump(exclude_none=True)
        if w.drill_hierarchy:
            cfg["drill_hierarchy"] = w.drill_hierarchy
        d.widgets.append(DashboardWidget(dataset_id=w.dataset_id, title=w.title, chart_type=w.chart_type,
                                         config=cfg, position=i, width=w.width))


def create(db: Session, user: User, workspace_id: str, body: DashboardIn) -> Dashboard:
    _validate_datasets(db, workspace_id, body)
    d = Dashboard(workspace_id=workspace_id, name=body.name, description=body.description, filters=body.filters,
                  created_by=user.id)
    db.add(d)
    _set_widgets(d, body)
    db.flush()
    audit_service.record(db, "dashboard.created", user_id=user.id, workspace_id=workspace_id, entity_type="dashboard",
                         entity_id=d.id, details={"name": d.name}, commit=False)
    db.commit()
    return d


def update(db: Session, user: User, d: Dashboard, body: DashboardIn) -> Dashboard:
    _validate_datasets(db, d.workspace_id, body)
    d.name, d.description, d.filters = body.name, body.description, body.filters
    _set_widgets(d, body)
    audit_service.record(db, "dashboard.updated", user_id=user.id, workspace_id=d.workspace_id, entity_type="dashboard",
                         entity_id=d.id, commit=False)
    db.commit()
    db.refresh(d)
    return d


def duplicate(db: Session, user: User, d: Dashboard) -> Dashboard:
    copy = Dashboard(workspace_id=d.workspace_id, name=f"{d.name} (copy)"[:160], description=d.description,
                     filters=d.filters, created_by=user.id)
    for w in d.widgets:
        copy.widgets.append(DashboardWidget(dataset_id=w.dataset_id, title=w.title, chart_type=w.chart_type,
                                            config=dict(w.config), position=w.position, width=w.width))
    db.add(copy)
    db.commit()
    return copy


def export(d: Dashboard) -> dict:
    return {
        "insightiq_dashboard": 1, "name": d.name, "description": d.description, "filters": d.filters,
        "widgets": [{"dataset_id": w.dataset_id, "title": w.title, "chart_type": w.chart_type, "config": w.config,
                     "width": w.width} for w in d.widgets],
    }


def widget_data(db: Session, workspace_id: str, d: Dashboard, filters: list[dict], date_range: dict | None) -> dict:
    """Compute every widget; dashboard-level filters apply only where the column exists in that widget's dataset."""
    frames: dict[str, object] = {}
    out = {}
    for w in d.widgets:
        try:
            if w.dataset_id not in frames:
                frames[w.dataset_id] = dataset_service.ready_dataset(db, workspace_id, w.dataset_id)[2]
            df = frames[w.dataset_id]
            spec = {k: v for k, v in w.config.items() if k != "drill_hierarchy"}
            spec["filters"] = list(spec.get("filters") or []) + [f for f in filters if f["column"] in df.columns]
            if date_range and (date_range.get("start") or date_range.get("end")):
                col = date_range.get("column") or (spec.get("date_dimension") or {}).get("column")
                if col and col in df.columns:
                    spec["date_range"] = {**date_range, "column": col}
            out[w.id] = aggregate(df, spec)
        except (QueryError, HTTPException) as e:
            out[w.id] = {"error": getattr(e, "detail", None) or str(e)}
    return out


def count(db: Session, workspace_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Dashboard).where(Dashboard.workspace_id == workspace_id)) or 0
