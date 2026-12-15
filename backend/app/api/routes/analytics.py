from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.analytics import engine
from app.api.deps import WorkspaceContext, ws_viewer
from app.core.database import get_db
from app.schemas.analytics import QueryIn
from app.services import analytics_service, dataset_service

router = APIRouter(prefix="/workspaces/{workspace_id}/analytics", tags=["Analytics"])


@router.get("/overview")
def overview(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    """Business performance across the workspace (best sales + expense datasets)."""
    return analytics_service.overview(db, ctx.id)


@router.post("/query")
def query(body: QueryIn, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    spec = body.model_dump(exclude={"dataset_id"}, exclude_none=True)
    return analytics_service.query(db, ctx.id, body.dataset_id, spec)


@router.get("/datasets/{dataset_id}/kpis")
def kpis(dataset_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    return analytics_service.dataset_kpis(db, ctx.id, dataset_id)


@router.get("/datasets/{dataset_id}/stats")
def stats(dataset_id: str, column: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    _, _, df = dataset_service.ready_dataset(db, ctx.id, dataset_id)
    try:
        return engine.describe(df, column)
    except engine.QueryError as e:
        raise HTTPException(422, str(e)) from None


@router.get("/datasets/{dataset_id}/correlation")
def correlation(dataset_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    _, _, df = dataset_service.ready_dataset(db, ctx.id, dataset_id)
    return engine.correlation(df)


@router.get("/datasets/{dataset_id}/distinct")
def distinct(dataset_id: str, column: str, limit: int = Query(200, ge=1, le=1000),
             ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    _, _, df = dataset_service.ready_dataset(db, ctx.id, dataset_id)
    try:
        return engine.distinct_values(df, column, limit)
    except engine.QueryError as e:
        raise HTTPException(422, str(e)) from None
