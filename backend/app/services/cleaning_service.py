from __future__ import annotations

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import cleaning
from app.analytics.profiler import preview_records
from app.models import CleaningOperation, Dataset, DatasetVersion, User
from app.services import audit_service, dataset_service


def _changed_rows_preview(before: pd.DataFrame, after: pd.DataFrame, limit: int = 15) -> dict:
    """Side-by-side sample of rows that changed (same-length frames) or were removed."""
    if len(before) == len(after) and list(before.columns) == list(after.columns):
        b = before.reset_index(drop=True).astype(str)
        a = after.reset_index(drop=True).astype(str)
        changed_idx = b.index[(b != a).any(axis=1)][:limit]
        return {
            "mode": "changed",
            "before": preview_records(before.reset_index(drop=True).loc[changed_idx], limit),
            "after": preview_records(after.reset_index(drop=True).loc[changed_idx], limit),
        }
    return {"mode": "sample", "before": preview_records(before, limit), "after": preview_records(after, limit)}


def preview(db: Session, workspace_id: str, dataset_id: str, operation: str, params: dict) -> dict:
    ds, v, df = dataset_service.ready_dataset(db, workspace_id, dataset_id)
    try:
        out, info = cleaning.apply(df, operation, params)
    except cleaning.CleaningError as e:
        raise HTTPException(422, str(e)) from None
    return {"operation": operation, "params": params, **info, "columns": list(out.columns),
            "comparison": _changed_rows_preview(df, out)}


def apply(db: Session, user: User, workspace_id: str, dataset_id: str, operation: str, params: dict) -> dict:
    ds, v, df = dataset_service.ready_dataset(db, workspace_id, dataset_id)
    try:
        out, info = cleaning.apply(df, operation, params)
    except cleaning.CleaningError as e:
        raise HTTPException(422, str(e)) from None
    if out.empty:
        raise HTTPException(422, "This operation would remove every row; it was not applied")
    new_v = dataset_service.create_version(db, ds, out, note=info["summary"], parent=v, user_id=user.id)
    op = CleaningOperation(
        dataset_id=ds.id, input_version_id=v.id, output_version_id=new_v.id, operation=operation, params=params,
        rows_before=info["rows_before"], rows_after=info["rows_after"], cells_changed=info["cells_changed"],
        summary=info["summary"], performed_by=user.id,
    )
    db.add(op)
    audit_service.record(db, "dataset.cleaned", user_id=user.id, workspace_id=workspace_id, entity_type="dataset",
                         entity_id=ds.id, details={"operation": operation, "version": new_v.version}, commit=False)
    db.commit()
    return {"operation_id": op.id, "version_id": new_v.id, "version": new_v.version, **info}


def history(db: Session, ds: Dataset) -> list[dict]:
    ops = db.scalars(select(CleaningOperation).where(CleaningOperation.dataset_id == ds.id).order_by(CleaningOperation.created_at))
    versions = {v.id: v.version for v in ds.versions}
    return [
        {"id": o.id, "operation": o.operation, "params": o.params, "summary": o.summary, "rows_before": o.rows_before,
         "rows_after": o.rows_after, "cells_changed": o.cells_changed, "input_version": versions.get(o.input_version_id),
         "output_version": versions.get(o.output_version_id), "output_version_id": o.output_version_id,
         "created_at": o.created_at}
        for o in ops
    ]


def revert(db: Session, user: User, workspace_id: str, dataset_id: str, version_id: str) -> dict:
    """Make an earlier version current. Versions are never deleted, so this is itself reversible."""
    ds = dataset_service.get_dataset(db, workspace_id, dataset_id)
    target = db.get(DatasetVersion, version_id)
    if target is None or target.dataset_id != ds.id:
        raise HTTPException(404, "Version not found")
    previous = ds.current_version_id
    ds.current_version_id = target.id
    cols = [c.name for c in target.columns]
    detected = {c.business_role: c.name for c in target.columns if c.business_role}
    ds.metric_config = dataset_service.merge_metric_config(ds.metric_config, detected, cols)
    db.add(CleaningOperation(
        dataset_id=ds.id, input_version_id=previous or target.id, output_version_id=target.id, operation="revert",
        params={"to_version": target.version}, rows_before=0, rows_after=target.row_count, cells_changed=0,
        summary=f"Reverted to version {target.version}", performed_by=user.id,
    ))
    audit_service.record(db, "dataset.reverted", user_id=user.id, workspace_id=workspace_id, entity_type="dataset",
                         entity_id=ds.id, details={"to_version": target.version}, commit=False)
    db.commit()
    return {"current_version_id": target.id, "version": target.version}


def outliers(db: Session, workspace_id: str, dataset_id: str, column: str, method: str, threshold: float | None) -> dict:
    ds, v, df = dataset_service.ready_dataset(db, workspace_id, dataset_id)
    if column not in df.columns or not pd.api.types.is_numeric_dtype(df[column]):
        raise HTTPException(422, "Choose a numeric column")
    mask, lo, hi = cleaning.outlier_mask(df[column], method, threshold)
    x = df[column].dropna()
    return {
        "column": column, "method": method, "lower_bound": lo, "upper_bound": hi, "outlier_count": int(mask.sum()),
        "total": int(len(df)), "stats": {"mean": float(x.mean()), "median": float(x.median()), "std": float(x.std()),
                                          "min": float(x.min()), "max": float(x.max())},
        "rows": preview_records(df[mask].sort_values(column, ascending=False), 100),
        "box": [float(x.min()), float(x.quantile(0.25)), float(x.median()), float(x.quantile(0.75)), float(x.max())],
    }
