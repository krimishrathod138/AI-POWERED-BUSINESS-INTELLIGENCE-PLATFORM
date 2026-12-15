"""Recovery for background work interrupted by a restart or crash.

Dataset imports run as FastAPI background tasks inside the web process. Jobs are recorded in the database, and the
original upload is always kept, so an interrupted import can be re-run safely:

* ``queued`` import jobs older than ``job_queue_grace_seconds`` (never picked up, e.g. the process died right after
  the upload) are processed again;
* ``running`` import jobs older than ``job_stale_minutes`` are put back in the queue and processed again;
* ``running`` anomaly/forecast jobs older than ``job_stale_minutes`` are marked failed (they run inside the request,
  so the user already saw an error and can simply run them again).

``process_dataset_job`` claims a job atomically (queued → running), so several workers can sweep at the same time
without processing a job twice. A daemon thread runs the sweep at startup and then every ``job_sweep_seconds``.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import utcnow
from app.models import AnalyticsJob, Dataset

log = logging.getLogger("insightiq.jobs")
INTERRUPTED = "Interrupted by a server restart. Please run it again."


def _aware(t: datetime | None) -> datetime | None:
    if t is None:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def recover(db: Session, now: datetime | None = None) -> list[str]:
    """Reset interrupted jobs. Returns the ids of import jobs that should be (re)processed."""
    s = get_settings()
    now = _aware(now or utcnow())
    stale = now - timedelta(minutes=s.job_stale_minutes)
    grace = now - timedelta(seconds=s.job_queue_grace_seconds)
    to_process: list[str] = []
    jobs = db.scalars(select(AnalyticsJob).where(AnalyticsJob.status.in_(("queued", "running")))).all()
    for j in jobs:
        if j.status == "running" and (_aware(j.started_at) or _aware(j.created_at)) < stale:
            if j.job_type == "profile":
                j.status, j.started_at = "queued", None
                to_process.append(j.id)
                log.warning("re-queued interrupted import job %s", j.id)
            else:
                j.status, j.error, j.finished_at = "failed", INTERRUPTED, now
                log.warning("marked interrupted %s job %s as failed", j.job_type, j.id)
        elif j.status == "queued" and j.job_type == "profile" and _aware(j.created_at) < grace:
            to_process.append(j.id)
    # A dataset stuck in "processing" with no job left to finish it would never leave that state.
    pending = {j.dataset_id for j in jobs if j.job_type == "profile"}
    for ds in db.scalars(select(Dataset).where(Dataset.status == "processing")).all():
        if ds.id not in pending and _aware(ds.created_at) < stale:
            if ds.current_version_id:
                ds.status = "ready"
            else:
                ds.status, ds.error = "failed", INTERRUPTED
    db.commit()
    return to_process


def sweep() -> int:
    from app.core.database import SessionLocal
    from app.services.dataset_service import process_dataset_job

    with SessionLocal() as db:
        ids = recover(db)
    for job_id in ids:
        process_dataset_job(job_id)  # claims atomically; skipped if another worker got it first
    return len(ids)


_stop = threading.Event()


def _loop() -> None:
    interval = get_settings().job_sweep_seconds
    while not _stop.is_set():
        try:
            sweep()
        except Exception:  # noqa: BLE001 – the sweeper must never die
            log.exception("job recovery sweep failed")
        _stop.wait(interval)


def start_sweeper() -> threading.Thread:
    _stop.clear()
    t = threading.Thread(target=_loop, name="job-recovery", daemon=True)
    t.start()
    return t


def stop_sweeper() -> None:
    _stop.set()
