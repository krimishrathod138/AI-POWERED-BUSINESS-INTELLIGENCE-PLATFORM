from datetime import timedelta

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.security import utcnow
from app.models import AnalyticsJob, Dataset, DatasetVersion
from app.services import dataset_service, job_recovery
from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset


def _versions(db, ds_id):
    return db.scalar(select(func.count()).select_from(DatasetVersion).where(DatasetVersion.dataset_id == ds_id))


def test_interrupted_import_is_resumed_and_stale_model_job_failed(client, user):
    ws = create_workspace(client, user)
    ds_id = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales")["id"]
    old = utcnow() - timedelta(hours=1)
    with SessionLocal() as db:
        # Simulate a crash mid-import: no version yet, job still "running", dataset "processing".
        ds = db.get(Dataset, ds_id)
        ds.status, ds.current_version_id = "processing", None
        db.flush()
        for v in db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == ds_id)).all():
            db.delete(v)
        job = db.scalar(select(AnalyticsJob).where(AnalyticsJob.dataset_id == ds_id, AnalyticsJob.job_type == "profile"))
        job.status, job.started_at, job.created_at = "running", old, old
        ml = AnalyticsJob(workspace_id=ws, dataset_id=ds_id, job_type="forecast", status="running", params={},
                          started_at=old, created_by=job.created_by)
        fresh = AnalyticsJob(workspace_id=ws, dataset_id=ds_id, job_type="anomaly", status="running", params={},
                             started_at=utcnow(), created_by=job.created_by)
        db.add_all([ml, fresh])
        db.commit()
        job_id, ml_id, fresh_id = job.id, ml.id, fresh.id

    assert job_recovery.sweep() == 1

    with SessionLocal() as db:
        assert db.get(Dataset, ds_id).status == "ready"
        assert db.get(AnalyticsJob, job_id).status == "completed"
        assert _versions(db, ds_id) == 1
        m = db.get(AnalyticsJob, ml_id)
        assert m.status == "failed" and "restart" in m.error
        assert db.get(AnalyticsJob, fresh_id).status == "running"  # still within the stale window: left alone
        db.get(AnalyticsJob, fresh_id).status = "completed"
        db.commit()
    r = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds_id}/preview", headers=user["headers"])
    assert r.status_code == 200

    # Nothing left to do: a second sweep is a no-op, and a finished job is never processed twice.
    assert job_recovery.sweep() == 0
    dataset_service.process_dataset_job(job_id)
    with SessionLocal() as db:
        assert _versions(db, ds_id) == 1


def test_orphaned_processing_dataset_is_failed_not_stuck(client, user):
    ws = create_workspace(client, user)
    ds_id = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales")["id"]
    with SessionLocal() as db:
        ds = db.get(Dataset, ds_id)
        ds.status, ds.current_version_id, ds.created_at = "processing", None, utcnow() - timedelta(hours=1)
        db.flush()
        for v in db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == ds_id)).all():
            db.delete(v)
        db.commit()  # its job is "completed", so nothing would ever finish this dataset
    job_recovery.sweep()
    with SessionLocal() as db:
        ds = db.get(Dataset, ds_id)
        assert ds.status == "failed" and "restart" in ds.error
