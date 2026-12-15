"""Anomaly detection and forecasting runs, recorded as analytics jobs with persisted results."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import kpis
from app.core.security import utcnow
from app.ml import anomaly, forecasting
from app.models import AnalyticsJob, AnomalyResult, ForecastModel, User
from app.services import audit_service, dataset_service


def _job(db: Session, user: User, workspace_id: str, dataset_id: str, kind: str, params: dict) -> AnalyticsJob:
    j = AnalyticsJob(workspace_id=workspace_id, dataset_id=dataset_id, job_type=kind, status="running", params=params,
                     started_at=utcnow(), created_by=user.id)
    db.add(j)
    db.commit()  # commit now: never hold a write transaction open during long model computation
    return j


def run_anomaly(db: Session, user: User, workspace_id: str, dataset_id: str, features: list[str] | None,
                contamination: float, date_column: str | None) -> AnomalyResult:
    ds, v, df = dataset_service.ready_dataset(db, workspace_id, dataset_id)
    roles = kpis.roles_of(ds.metric_config)
    feats = features or [roles[r] for r in ("revenue", "quantity", "cost", "expense") if roles.get(r)]
    if not feats:
        feats = [c.name for c in v.columns if c.semantic_type == "numeric"][:3]
    ctx_cols = [roles[r] for r in ("date", "order_id", "product", "customer", "vendor", "region", "department", "expense_category") if roles.get(r)]
    params = {"features": feats, "contamination": contamination}
    job = _job(db, user, workspace_id, dataset_id, "anomaly", params)
    try:
        rec = anomaly.detect_records(df, feats, contamination, ctx_cols)
        date_col = date_column or roles.get("date")
        ts = anomaly.detect_timeseries(df, date_col, feats[0]) if date_col else {"series": [], "anomalies": []}
    except anomaly.AnomalyError as e:
        job.status, job.error, job.finished_at = "failed", str(e), utcnow()
        db.commit()
        raise HTTPException(422, str(e)) from None
    summary = {k: rec[k] for k in ("method", "features", "severity_counts", "returned", "note")}
    summary["scatter"] = rec["scatter"]
    summary["timeseries"] = ts
    r = AnomalyResult(workspace_id=workspace_id, dataset_id=ds.id, version_id=v.id, method="isolation_forest+robust_z",
                      params=params, total_records=rec["total_records"], anomaly_count=rec["anomaly_count"],
                      summary=summary, anomalies=rec["anomalies"], created_by=user.id)
    db.add(r)
    db.flush()
    job.status, job.result_ref, job.finished_at = "completed", r.id, utcnow()
    audit_service.record(db, "anomaly.run", user_id=user.id, workspace_id=workspace_id, entity_type="dataset", entity_id=ds.id,
                         details={"anomalies": rec["anomaly_count"]}, commit=False)
    db.commit()
    return r


def anomaly_out(r: AnomalyResult) -> dict:
    return {"id": r.id, "dataset_id": r.dataset_id, "version_id": r.version_id, "method": r.method, "params": r.params,
            "total_records": r.total_records, "anomaly_count": r.anomaly_count, "summary": r.summary,
            "anomalies": r.anomalies, "created_at": r.created_at}


def run_forecast(db: Session, user: User, workspace_id: str, dataset_id: str, target: str | None, date_column: str | None,
                 frequency: str, horizon: int) -> ForecastModel:
    ds, v, df = dataset_service.ready_dataset(db, workspace_id, dataset_id)
    roles = kpis.roles_of(ds.metric_config)
    target = target or roles.get("revenue") or roles.get("expense") or roles.get("cost")
    date_column = date_column or roles.get("date")
    if not target or not date_column:
        raise HTTPException(422, "Choose a date column and a numeric target column")
    job = _job(db, user, workspace_id, dataset_id, "forecast", {"target": target, "horizon": horizon})
    try:
        res = forecasting.forecast(df, date_column, target, frequency, horizon)
    except forecasting.ForecastError as e:
        job.status, job.error, job.finished_at = "failed", str(e), utcnow()
        db.commit()
        raise HTTPException(422, str(e)) from None
    fm = ForecastModel(workspace_id=workspace_id, dataset_id=ds.id, version_id=v.id, target_column=target, date_column=date_column,
                       frequency=frequency, horizon=horizon, best_model=res.get("best_model"),
                       rmse=(res.get("metrics") or {}).get("rmse"), result=res, created_by=user.id)
    db.add(fm)
    db.flush()
    job.status = "completed" if res["status"] == "ok" else res["status"]
    job.result_ref, job.finished_at = fm.id, utcnow()
    audit_service.record(db, "forecast.run", user_id=user.id, workspace_id=workspace_id, entity_type="dataset", entity_id=ds.id,
                         details={"target": target, "status": res["status"]}, commit=False)
    db.commit()
    return fm


def forecast_out(f: ForecastModel) -> dict:
    return {"id": f.id, "dataset_id": f.dataset_id, "target_column": f.target_column, "date_column": f.date_column,
            "frequency": f.frequency, "horizon": f.horizon, "best_model": f.best_model, "rmse": f.rmse,
            "created_at": f.created_at, **f.result}


def latest(db: Session, model, workspace_id: str, limit: int = 20):
    return list(db.scalars(select(model).where(model.workspace_id == workspace_id).order_by(model.created_at.desc()).limit(limit)))
