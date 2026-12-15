from __future__ import annotations

import io

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.analytics.profiler import preview_records
from app.analytics.roles import ROLES, dataset_kind
from app.api.deps import WorkspaceContext, ws_analyst, ws_viewer
from app.core.config import get_settings
from app.core.database import get_db
from app.models import AnalyticsJob, DataProfile, Dataset, DatasetVersion
from app.schemas.common import Page, paginate_params
from app.schemas.dataset import (
    ColumnOut, DatasetDetail, DatasetOut, DatasetUpdate, ImportIn, MetricConfigIn, PreviewOut, VersionOut,
)
from app.services import audit_service, dataset_service
from app.utils import storage

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["Datasets"])


def _enrich(db: Session, ds: Dataset) -> dict:
    extra: dict = {}
    if ds.current_version_id:
        v = db.get(DatasetVersion, ds.current_version_id)
        prof = db.scalar(select(DataProfile).where(DataProfile.version_id == ds.current_version_id))
        extra = {"row_count": v.row_count, "column_count": v.column_count, "version": v.version,
                 "quality_score": prof.quality_score if prof else None}
    roles = {k: v for k, v in (ds.metric_config or {}).items() if not k.startswith("_")}
    extra["kind"] = dataset_kind(roles) if ds.current_version_id else None
    return extra


# ------------------------------------------------------------------ uploads
@router.post("/uploads", tags=["Uploads"])
async def stage_upload(
    file: UploadFile = File(...), ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)
):
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds the {get_settings().max_upload_mb} MB limit")
    return dataset_service.stage_upload(db, ctx.id, file.filename or "upload.csv", data)


@router.get("/uploads/{upload_id}/preview", tags=["Uploads"])
def preview_upload(upload_id: str, sheet: str | None = None, ctx: WorkspaceContext = Depends(ws_analyst)):
    return dataset_service.preview_staged(ctx.id, upload_id, sheet)


@router.post("/uploads/{upload_id}/import", response_model=DatasetOut, status_code=201, tags=["Uploads"])
def import_upload(
    upload_id: str, body: ImportIn, background: BackgroundTasks,
    ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db),
):
    ds, job = dataset_service.import_staged(
        db, ctx.user, ctx.id, upload_id, body.name, body.description, body.sheet, body.allow_duplicate
    )
    background.add_task(dataset_service.process_dataset_job, job.id)
    return DatasetOut.model_validate(ds)


@router.get("/uploads/history", tags=["Uploads"])
def upload_history(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Dataset, AnalyticsJob)
        .outerjoin(AnalyticsJob, (AnalyticsJob.dataset_id == Dataset.id) & (AnalyticsJob.job_type == "profile"))
        .where(Dataset.workspace_id == ctx.id)
        .order_by(Dataset.created_at.desc())
        .limit(200)
    ).all()
    return [
        {"dataset_id": d.id, "name": d.name, "filename": d.original_filename, "file_type": d.file_type,
         "file_size": d.file_size, "status": d.status, "error": d.error, "uploaded_at": d.created_at,
         "job_status": j.status if j else None, "finished_at": j.finished_at if j else None}
        for d, j in rows
    ]


# ------------------------------------------------------------------ datasets
@router.get("/datasets", response_model=Page[DatasetOut])
def list_datasets(
    page: int = 1, page_size: int = 50, q: str | None = Query(default=None, max_length=100),
    ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db),
):
    offset, limit = paginate_params(page, page_size)
    stmt = select(Dataset).where(Dataset.workspace_id == ctx.id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Dataset.name).like(like), func.lower(Dataset.original_filename).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Dataset.created_at.desc()).offset(offset).limit(limit))
    items = [DatasetOut.model_validate(d).model_copy(update=_enrich(db, d)) for d in rows]
    return Page(items=items, total=total, page=page, page_size=limit)


@router.get("/datasets/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    cols = []
    if ds.current_version_id:
        v = db.get(DatasetVersion, ds.current_version_id)
        cols = [ColumnOut.model_validate(c) for c in v.columns]
    return DatasetDetail.model_validate(ds).model_copy(update={**_enrich(db, ds), "columns": cols})


@router.patch("/datasets/{dataset_id}", response_model=DatasetOut)
def update_dataset(dataset_id: str, body: DatasetUpdate, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(ds, k, v)
    db.commit()
    return DatasetOut.model_validate(ds).model_copy(update=_enrich(db, ds))


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    dataset_service.delete_dataset(db, ctx.user, ds)


@router.post("/datasets/{dataset_id}/reimport", response_model=VersionOut)
def reimport_dataset(dataset_id: str, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    """Re-parse the stored original file (e.g. after parser improvements) into a new version."""
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    return VersionOut.model_validate(dataset_service.reimport_dataset(db, ctx.user, ds))


@router.get("/datasets/{dataset_id}/versions", response_model=list[VersionOut])
def list_versions(dataset_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    return [VersionOut.model_validate(v) for v in ds.versions]


@router.get("/datasets/{dataset_id}/preview", response_model=PreviewOut)
def preview(
    dataset_id: str, version_id: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500),
    search: str | None = Query(default=None, max_length=100), sort: str | None = None, desc: bool = False,
    ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db),
):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    v = dataset_service.get_version(db, ds, version_id)
    df = dataset_service.load_df(v)
    if search:
        mask = df.astype(str).apply(lambda col: col.str.contains(search, case=False, regex=False)).any(axis=1)
        df = df[mask]
    if sort and sort in df.columns:
        df = df.sort_values(sort, ascending=not desc, na_position="last")
    return PreviewOut(columns=list(df.columns), rows=preview_records(df, limit, offset), total=len(df),
                      offset=offset, limit=limit, version_id=v.id)


@router.get("/datasets/{dataset_id}/profile")
def profile(dataset_id: str, version_id: str | None = None, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    v = dataset_service.get_version(db, ds, version_id)
    prof = db.scalar(select(DataProfile).where(DataProfile.version_id == v.id))
    if prof is None:
        raise HTTPException(404, "Profile not available")
    return {"dataset_id": ds.id, "version_id": v.id, "version": v.version, "generated_at": prof.created_at, **prof.profile}


@router.put("/datasets/{dataset_id}/metric-config", response_model=DatasetOut)
def set_metric_config(
    dataset_id: str, body: MetricConfigIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)
):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    v = dataset_service.get_version(db, ds)
    cols = {c.name for c in v.columns}
    cfg = dict(ds.metric_config or {})
    manual = set(cfg.get("_manual", []))
    for role, col in body.roles.items():
        if role not in ROLES:
            raise HTTPException(422, f"Unknown role '{role}'")
        if col is not None and col not in cols:
            raise HTTPException(422, f"Column '{col}' does not exist")
        if col is None:
            cfg.pop(role, None)
        else:
            cfg[role] = col
        manual.add(role)
    cfg["_manual"] = sorted(manual)
    ds.metric_config = cfg
    audit_service.record(db, "dataset.metric_config", user_id=ctx.user.id, workspace_id=ctx.id, entity_type="dataset",
                         entity_id=ds.id, details=body.roles, commit=False)
    db.commit()
    return DatasetOut.model_validate(ds).model_copy(update=_enrich(db, ds))


@router.get("/datasets/{dataset_id}/download")
def download(
    dataset_id: str, version_id: str | None = None, original: bool = False,
    ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db),
):
    ds = dataset_service.get_dataset(db, ctx.id, dataset_id)
    if original:
        return FileResponse(storage.resolve_inside(ds.stored_path), filename=ds.original_filename)
    v = dataset_service.get_version(db, ds, version_id)
    buf = io.StringIO()
    dataset_service.load_df(v).to_csv(buf, index=False)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{ds.table_name}_v{v.version}.csv"'},
    )


@router.get("/jobs/{job_id}", tags=["Jobs"])
def get_job(job_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    job = db.get(AnalyticsJob, job_id)
    if job is None or job.workspace_id != ctx.id:
        raise HTTPException(404, "Job not found")
    return {"id": job.id, "job_type": job.job_type, "status": job.status, "error": job.error,
            "result_ref": job.result_ref, "created_at": job.created_at, "finished_at": job.finished_at}
