from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, ws_analyst, ws_viewer
from app.core.database import get_db
from app.models import GeneratedReport, User
from app.services import report_service
from app.utils import storage

router = APIRouter(prefix="/workspaces/{workspace_id}/reports", tags=["Reports"])


class ReportIn(BaseModel):
    title: str = Field(default="Executive Business Report", min_length=2, max_length=200)
    format: str = Field(default="pdf", pattern="^(pdf|xlsx|csv)$")
    sections: list[str] | None = None


def _out(r: GeneratedReport, email: str | None = None) -> dict:
    return {"id": r.id, "title": r.title, "format": r.format, "file_size": r.file_size, "sections": r.sections,
            "dataset_ids": r.dataset_ids, "created_at": r.created_at, "created_by": email}


@router.get("/sections")
def sections():
    return report_service.ALL_SECTIONS


@router.post("", status_code=201)
def generate(body: ReportIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    if body.sections:
        bad = set(body.sections) - set(report_service.ALL_SECTIONS)
        if bad:
            raise HTTPException(422, f"Unknown sections: {', '.join(sorted(bad))}")
    return _out(report_service.generate(db, ctx.user, ctx.id, body.title, body.format, body.sections), ctx.user.email)


@router.get("")
def history(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    rows = db.execute(select(GeneratedReport, User.email).outerjoin(User, User.id == GeneratedReport.created_by)
                      .where(GeneratedReport.workspace_id == ctx.id).order_by(GeneratedReport.created_at.desc()).limit(200)).all()
    return [_out(r, e) for r, e in rows]


def _get(db, ws, rid) -> GeneratedReport:
    r = db.get(GeneratedReport, rid)
    if r is None or r.workspace_id != ws:
        raise HTTPException(404, "Report not found")
    return r


@router.get("/{report_id}/download")
def download(report_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    r = _get(db, ctx.id, report_id)
    path = storage.resolve_inside(r.file_path)
    if not path.exists():
        raise HTTPException(410, "Report file no longer exists")
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", r.title).strip("_") or "report"
    return FileResponse(path, media_type=report_service.MEDIA[r.format], filename=f"{name}_{r.created_at:%Y%m%d}.{r.format}")


@router.delete("/{report_id}", status_code=204)
def delete(report_id: str, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    r = _get(db, ctx.id, report_id)
    storage.resolve_inside(r.file_path).unlink(missing_ok=True)
    db.delete(r)
    db.commit()
