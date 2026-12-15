"""Dataset lifecycle: staged upload → preview → import → versioned Parquet + profile."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import time
import uuid
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.analytics import ingestion
from app.analytics.profiler import preview_records, profile_frame
from app.analytics.roles import ROLES
from app.core.config import get_settings
from app.core.security import utcnow
from app.models import AnalyticsJob, DataProfile, Dataset, DatasetColumn, DatasetVersion, User
from app.services import audit_service
from app.utils import storage

log = logging.getLogger("insightiq.datasets")
STAGING_TTL_SECONDS = 24 * 3600


# ------------------------------------------------------------------ staging
def _staging_dir(workspace_id: str) -> Path:
    d = storage.workspace_dir(workspace_id) / "staging"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _cleanup_staging(d: Path) -> None:
    now = time.time()
    for p in d.iterdir():
        if now - p.stat().st_mtime > STAGING_TTL_SECONDS:
            p.unlink(missing_ok=True)


def stage_upload(db: Session, workspace_id: str, filename: str, data: bytes) -> dict:
    s = get_settings()
    ext = Path(filename).suffix.lower()
    if ext not in s.allowed_extensions:
        raise HTTPException(415, f"Unsupported file type '{ext}'. Allowed: CSV, XLSX, XLS")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds the {s.max_upload_mb} MB limit")
    try:
        ingestion.validate_content(data, ext)
        sheets = ingestion.list_sheets(data, ext)
        preview_df = ingestion.read_table(data, ext, sheets[0] if sheets else None, nrows=200)
    except ingestion.IngestionError as e:
        raise HTTPException(422, str(e)) from None

    d = _staging_dir(workspace_id)
    _cleanup_staging(d)
    upload_id = uuid.uuid4().hex
    (d / f"{upload_id}{ext}").write_bytes(data)
    (d / f"{upload_id}.json").write_text(json.dumps({"filename": storage.safe_filename(filename), "ext": ext}))
    file_hash = hashlib.sha256(data).hexdigest()
    dup = db.scalar(select(Dataset).where(Dataset.workspace_id == workspace_id, Dataset.file_hash == file_hash))
    return {
        "upload_id": upload_id,
        "filename": filename,
        "file_type": ext.lstrip("."),
        "file_size": len(data),
        "sheets": sheets,
        "selected_sheet": sheets[0] if sheets else None,
        "duplicate_of": {"id": dup.id, "name": dup.name} if dup else None,
        **_preview_payload(preview_df),
    }


def ingestion_notes(df: pd.DataFrame) -> list[str]:
    """Human-readable notes on what the parser did to the sheet layout (title rows, summary/total rows)."""
    info = df.attrs.get("ingestion") or {}
    notes = []
    if info.get("skipped_top_rows"):
        notes.append(f"Header found on row {info['header_row']}; {info['skipped_top_rows']} title/blank row(s) above it were skipped.")
    if info.get("footer_rows_removed"):
        notes.append(f"{info['footer_rows_removed']} total/summary row(s) below the data were removed.")
    return notes


def _preview_payload(df: pd.DataFrame) -> dict:
    prof = profile_frame(df.head(200))
    return {
        "columns": [{"name": c["name"], "semantic_type": c["semantic_type"], "dtype": c["dtype"]} for c in prof["columns"]],
        "rows": preview_records(df, 20),
        "preview_row_count": int(min(len(df), 200)),
        "ingestion_notes": ingestion_notes(df),
    }


def _import_note(base: str, df: pd.DataFrame) -> str:
    notes = ingestion_notes(df)
    return f"{base} ({' '.join(notes)})" if notes else base


def reimport_dataset(db: Session, user: User, ds: Dataset) -> DatasetVersion:
    """Re-parse the preserved original file with the current parser into a new version (older versions are kept)."""
    if not ds.stored_path:
        raise HTTPException(409, "The original file is not available for this dataset")
    try:
        path = storage.resolve_inside(ds.stored_path)
        df = ingestion.read_table(path.read_bytes(), f".{ds.file_type}", ds.sheet_name)
    except ingestion.IngestionError as e:
        raise HTTPException(422, str(e)) from None
    except FileNotFoundError:
        raise HTTPException(409, "The original file is not available for this dataset") from None
    if df.empty:
        raise HTTPException(422, "The file contains no data rows")
    parent = db.get(DatasetVersion, ds.current_version_id) if ds.current_version_id else None
    v = create_version(db, ds, df, note=_import_note("Re-imported from the original file", df), parent=parent, user_id=user.id)
    ds.status, ds.error = "ready", None
    audit_service.record(db, "dataset.reimported", user_id=user.id, workspace_id=ds.workspace_id, entity_type="dataset",
                         entity_id=ds.id, details={"version": v.version}, commit=False)
    db.commit()
    return v


def _load_staged(workspace_id: str, upload_id: str) -> tuple[bytes, dict]:
    if not re.fullmatch(r"[0-9a-f]{32}", upload_id):
        raise HTTPException(404, "Upload not found or expired")
    d = _staging_dir(workspace_id)
    meta_p = d / f"{upload_id}.json"
    if not meta_p.exists():
        raise HTTPException(404, "Upload not found or expired")
    meta = json.loads(meta_p.read_text())
    return (d / f"{upload_id}{meta['ext']}").read_bytes(), meta


def preview_staged(workspace_id: str, upload_id: str, sheet: str | None) -> dict:
    data, meta = _load_staged(workspace_id, upload_id)
    try:
        df = ingestion.read_table(data, meta["ext"], sheet, nrows=200)
    except ingestion.IngestionError as e:
        raise HTTPException(422, str(e)) from None
    return {"upload_id": upload_id, "selected_sheet": sheet, **_preview_payload(df)}


def _table_name(db: Session, workspace_id: str, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or "dataset"
    if base[0].isdigit():
        base = f"t_{base}"
    existing = set(db.scalars(select(Dataset.table_name).where(Dataset.workspace_id == workspace_id)))
    cand, i = base, 2
    while cand in existing:
        cand = f"{base}_{i}"
        i += 1
    return cand


def import_staged(
    db: Session, user: User, workspace_id: str, upload_id: str, name: str, description: str | None,
    sheet: str | None, allow_duplicate: bool,
) -> tuple[Dataset, AnalyticsJob]:
    data, meta = _load_staged(workspace_id, upload_id)
    file_hash = hashlib.sha256(data).hexdigest()
    if not allow_duplicate:
        dup = db.scalar(select(Dataset).where(Dataset.workspace_id == workspace_id, Dataset.file_hash == file_hash))
        if dup:
            raise HTTPException(409, f"This file was already imported as '{dup.name}'. Set allow_duplicate to import again.")
    if meta["ext"] != ".csv":
        sheets = ingestion.list_sheets(data, meta["ext"])
        if sheet is not None and sheet not in sheets:
            raise HTTPException(422, "Selected worksheet does not exist")
        sheet = sheet or sheets[0]
    ds = Dataset(
        workspace_id=workspace_id, name=name.strip(), description=description, table_name=_table_name(db, workspace_id, name),
        original_filename=meta["filename"], stored_path="", file_type=meta["ext"].lstrip("."), sheet_name=sheet,
        file_size=len(data), file_hash=file_hash, status="processing", uploaded_by=user.id,
    )
    db.add(ds)
    db.flush()
    ddir = storage.dataset_dir(workspace_id, ds.id)
    original = ddir / "original" / meta["filename"]
    original.write_bytes(data)  # preserved byte-for-byte, never modified
    ds.stored_path = storage.relative(original)
    job = AnalyticsJob(workspace_id=workspace_id, dataset_id=ds.id, job_type="profile", status="queued",
                       params={"sheet": sheet}, created_by=user.id)
    db.add(job)
    audit_service.record(db, "dataset.uploaded", user_id=user.id, workspace_id=workspace_id, entity_type="dataset",
                         entity_id=ds.id, details={"name": ds.name, "file": meta["filename"], "size": len(data)}, commit=False)
    db.commit()
    stg = _staging_dir(workspace_id)
    (stg / f"{upload_id}{meta['ext']}").unlink(missing_ok=True)
    (stg / f"{upload_id}.json").unlink(missing_ok=True)
    return ds, job


def process_dataset_job(job_id: str) -> None:
    """Background job: parse original → v1 parquet → profile. Uses its own DB session."""
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        # Atomic claim: with several workers (or the recovery sweeper) only one runs a given job.
        claimed = db.execute(
            update(AnalyticsJob).where(AnalyticsJob.id == job_id, AnalyticsJob.status == "queued")
            .values(status="running", started_at=utcnow())
        ).rowcount
        db.commit()
        if not claimed:
            return
        job = db.get(AnalyticsJob, job_id)
        ds = db.get(Dataset, job.dataset_id)
        try:
            path = storage.resolve_inside(ds.stored_path)
            df = ingestion.read_table(path.read_bytes(), f".{ds.file_type}", ds.sheet_name)
            if df.empty:
                raise ingestion.IngestionError("The file contains no data rows")
            v = create_version(db, ds, df, note=_import_note("Original import", df), parent=None, user_id=job.created_by)
            ds.status = "ready"
            job.status, job.result_ref = "completed", v.id
        except Exception as e:  # noqa: BLE001
            log.exception("Dataset processing failed for %s", ds.id)
            db.rollback()
            ds = db.get(Dataset, job.dataset_id)
            job = db.get(AnalyticsJob, job_id)
            ds.status, ds.error = "failed", str(e)[:500]
            job.status, job.error = "failed", str(e)[:500]
        job.finished_at = utcnow()
        db.commit()


# ------------------------------------------------------------------ versions
def create_version(
    db: Session, ds: Dataset, df: pd.DataFrame, note: str, parent: DatasetVersion | None, user_id: str | None
) -> DatasetVersion:
    next_no = (db.scalar(select(func.max(DatasetVersion.version)).where(DatasetVersion.dataset_id == ds.id)) or 0) + 1
    ddir = storage.dataset_dir(ds.workspace_id, ds.id)
    ppath = ddir / "versions" / f"v{next_no}.parquet"
    ingestion.to_parquet(df, ppath)
    df = ingestion.read_parquet(ppath)  # profile exactly what is stored
    prof = profile_frame(df)
    v = DatasetVersion(
        dataset_id=ds.id, version=next_no, parent_version_id=parent.id if parent else None,
        parquet_path=storage.relative(ppath), row_count=prof["row_count"], column_count=prof["column_count"],
        note=note[:255], created_by=user_id,
    )
    db.add(v)
    db.flush()
    for i, c in enumerate(prof["columns"]):
        db.add(DatasetColumn(
            version_id=v.id, position=i, name=c["name"], dtype=c["dtype"], semantic_type=c["semantic_type"],
            business_role=c.get("business_role"), null_count=c["null_count"], unique_count=c["unique_count"],
            is_identifier=c["is_identifier"], stats=c["stats"],
        ))
    db.add(DataProfile(
        version_id=v.id, row_count=prof["row_count"], column_count=prof["column_count"],
        missing_cells=prof["missing_cells"], duplicate_rows=prof["duplicate_rows"],
        quality_score=prof["quality_score"], profile=prof,
    ))
    ds.current_version_id = v.id
    ds.metric_config = merge_metric_config(ds.metric_config, prof["roles"], list(df.columns))
    return v


def merge_metric_config(existing: dict | None, detected: dict, columns: list[str]) -> dict:
    """Keep manually configured roles whose columns still exist; fill the rest from auto-detection."""
    existing = existing or {}
    manual = set(existing.get("_manual", []))
    out: dict = {"_manual": []}
    for role in ROLES:
        col = existing.get(role)
        if role in manual and (col is None or col in columns):
            out[role] = col
            out["_manual"].append(role)
        elif detected.get(role) in columns:
            out[role] = detected[role]
    return out


# ------------------------------------------------------------------ reads
def get_dataset(db: Session, workspace_id: str, dataset_id: str) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    if ds is None or ds.workspace_id != workspace_id:
        raise HTTPException(404, "Dataset not found")
    return ds


def get_version(db: Session, ds: Dataset, version_id: str | None = None) -> DatasetVersion:
    vid = version_id or ds.current_version_id
    if vid is None:
        raise HTTPException(409, f"Dataset is {ds.status}; no data version is available yet")
    v = db.get(DatasetVersion, vid)
    if v is None or v.dataset_id != ds.id:
        raise HTTPException(404, "Dataset version not found")
    return v


@lru_cache(maxsize=32)
def _read_cached(path: str, mtime: float) -> pd.DataFrame:
    return ingestion.read_parquet(Path(path))


def load_df(v: DatasetVersion) -> pd.DataFrame:
    p = storage.resolve_inside(v.parquet_path)
    return _read_cached(str(p), p.stat().st_mtime).copy()


def ready_dataset(db: Session, workspace_id: str, dataset_id: str) -> tuple[Dataset, DatasetVersion, pd.DataFrame]:
    ds = get_dataset(db, workspace_id, dataset_id)
    v = get_version(db, ds)
    return ds, v, load_df(v)


def delete_dataset(db: Session, user: User, ds: Dataset) -> None:
    ddir = storage.dataset_dir(ds.workspace_id, ds.id)
    db.delete(ds)
    audit_service.record(db, "dataset.deleted", user_id=user.id, workspace_id=ds.workspace_id, entity_type="dataset",
                         entity_id=ds.id, details={"name": ds.name}, commit=False)
    db.commit()
    shutil.rmtree(ddir, ignore_errors=True)
