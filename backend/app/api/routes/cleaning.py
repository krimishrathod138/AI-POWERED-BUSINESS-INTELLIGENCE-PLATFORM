from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analytics import cleaning
from app.api.deps import WorkspaceContext, ws_analyst, ws_viewer
from app.core.database import get_db
from app.services import cleaning_service, dataset_service

router = APIRouter(prefix="/workspaces/{workspace_id}/datasets/{dataset_id}/cleaning", tags=["Data Cleaning"])


class CleaningIn(BaseModel):
    operation: str = Field(pattern="^(" + "|".join(cleaning.OPERATIONS) + ")$")
    params: dict[str, Any] = {}


class RevertIn(BaseModel):
    version_id: str


@router.get("/operations")
def operations():
    return sorted(cleaning.OPERATIONS)


@router.get("/issues")
def issues(dataset_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    _, v, df = dataset_service.ready_dataset(db, ctx.id, dataset_id)
    return {"version_id": v.id, "issues": cleaning.detect_issues(df)}


@router.post("/preview")
def preview(dataset_id: str, body: CleaningIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    return cleaning_service.preview(db, ctx.id, dataset_id, body.operation, body.params)


@router.post("/apply")
def apply(dataset_id: str, body: CleaningIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    return cleaning_service.apply(db, ctx.user, ctx.id, dataset_id, body.operation, body.params)


@router.get("/history")
def history(dataset_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    return cleaning_service.history(db, ds)


@router.post("/revert")
def revert(dataset_id: str, body: RevertIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    return cleaning_service.revert(db, ctx.user, ctx.id, dataset_id, body.version_id)


@router.get("/outliers")
def outliers(
    dataset_id: str, column: str, method: str = Query("iqr", pattern="^(iqr|zscore)$"), threshold: float | None = None,
    ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db),
):
    return cleaning_service.outliers(db, ctx.id, dataset_id, column, method, threshold)
