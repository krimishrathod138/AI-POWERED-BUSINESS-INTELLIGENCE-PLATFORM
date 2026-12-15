from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, ws_analyst, ws_viewer
from app.core.database import get_db
from app.models import AnomalyResult, ForecastModel
from app.services import insights_service, ml_service

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["Insights & ML"])


class AnomalyIn(BaseModel):
    dataset_id: str
    features: list[str] | None = Field(default=None, max_length=8)
    contamination: float = Field(default=0.01, gt=0, le=0.2)
    date_column: str | None = None


class ForecastIn(BaseModel):
    dataset_id: str
    target_column: str | None = None
    date_column: str | None = None
    frequency: str = Field(default="month", pattern="^(month|week|day)$")
    horizon: int = Field(default=6, ge=1, le=90)


@router.get("/insights")
def insights(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    res = insights_service.workspace_insights(db, ctx.id)
    return {"insights": res["insights"], "counts": res["counts"]}


@router.post("/anomalies", status_code=201)
def run_anomalies(body: AnomalyIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    r = ml_service.run_anomaly(db, ctx.user, ctx.id, body.dataset_id, body.features, body.contamination, body.date_column)
    return ml_service.anomaly_out(r)


@router.get("/anomalies")
def list_anomalies(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    return [{"id": r.id, "dataset_id": r.dataset_id, "anomaly_count": r.anomaly_count, "total_records": r.total_records,
             "params": r.params, "created_at": r.created_at} for r in ml_service.latest(db, AnomalyResult, ctx.id)]


@router.get("/anomalies/{result_id}")
def get_anomaly(result_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    r = db.get(AnomalyResult, result_id)
    if r is None or r.workspace_id != ctx.id:
        raise HTTPException(404, "Result not found")
    return ml_service.anomaly_out(r)


@router.post("/forecasts", status_code=201)
def run_forecast(body: ForecastIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    f = ml_service.run_forecast(db, ctx.user, ctx.id, body.dataset_id, body.target_column, body.date_column, body.frequency, body.horizon)
    return ml_service.forecast_out(f)


@router.get("/forecasts")
def list_forecasts(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    return [{"id": f.id, "dataset_id": f.dataset_id, "target_column": f.target_column, "best_model": f.best_model,
             "rmse": f.rmse, "horizon": f.horizon, "status": f.result.get("status"), "created_at": f.created_at}
            for f in ml_service.latest(db, ForecastModel, ctx.id)]


@router.get("/forecasts/{forecast_id}")
def get_forecast(forecast_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    f = db.get(ForecastModel, forecast_id)
    if f is None or f.workspace_id != ctx.id:
        raise HTTPException(404, "Forecast not found")
    return ml_service.forecast_out(f)
