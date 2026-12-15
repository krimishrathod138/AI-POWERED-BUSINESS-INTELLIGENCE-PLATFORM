from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, ws_analyst, ws_viewer
from app.core.database import get_db
from app.models import Dashboard
from app.schemas.analytics import DashboardDataIn, DashboardIn, DashboardOut
from app.services import audit_service, dashboard_service

router = APIRouter(prefix="/workspaces/{workspace_id}/dashboards", tags=["Dashboards"])


@router.get("", response_model=list[DashboardOut])
def list_dashboards(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    rows = db.scalars(select(Dashboard).where(Dashboard.workspace_id == ctx.id).order_by(Dashboard.updated_at.desc()))
    return [dashboard_service.to_out(d, with_widgets=False) for d in rows]


@router.post("", response_model=DashboardOut, status_code=201)
def create(body: DashboardIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    return dashboard_service.to_out(dashboard_service.create(db, ctx.user, ctx.id, body))


@router.post("/import", response_model=DashboardOut, status_code=201)
def import_dashboard(body: dict, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    if body.get("insightiq_dashboard") != 1:
        raise HTTPException(422, "Not an InsightIQ dashboard export")
    data = DashboardIn.model_validate({k: body.get(k) for k in ("name", "description", "filters", "widgets")})
    return dashboard_service.to_out(dashboard_service.create(db, ctx.user, ctx.id, data))


@router.get("/{dashboard_id}", response_model=DashboardOut)
def get(dashboard_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    return dashboard_service.to_out(dashboard_service.get(db, ctx.id, dashboard_id))


@router.put("/{dashboard_id}", response_model=DashboardOut)
def update(dashboard_id: str, body: DashboardIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    d = dashboard_service.get(db, ctx.id, dashboard_id)
    return dashboard_service.to_out(dashboard_service.update(db, ctx.user, d, body))


@router.post("/{dashboard_id}/duplicate", response_model=DashboardOut, status_code=201)
def duplicate(dashboard_id: str, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    d = dashboard_service.get(db, ctx.id, dashboard_id)
    return dashboard_service.to_out(dashboard_service.duplicate(db, ctx.user, d))


@router.delete("/{dashboard_id}", status_code=204)
def delete(dashboard_id: str, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    d = dashboard_service.get(db, ctx.id, dashboard_id)
    db.delete(d)
    audit_service.record(db, "dashboard.deleted", user_id=ctx.user.id, workspace_id=ctx.id, entity_type="dashboard",
                         entity_id=dashboard_id, details={"name": d.name}, commit=False)
    db.commit()


@router.get("/{dashboard_id}/export")
def export(dashboard_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    return dashboard_service.export(dashboard_service.get(db, ctx.id, dashboard_id))


@router.post("/{dashboard_id}/data")
def data(dashboard_id: str, body: DashboardDataIn, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    d = dashboard_service.get(db, ctx.id, dashboard_id)
    return dashboard_service.widget_data(
        db, ctx.id, d, [f.model_dump() for f in body.filters], body.date_range.model_dump() if body.date_range else None
    )
