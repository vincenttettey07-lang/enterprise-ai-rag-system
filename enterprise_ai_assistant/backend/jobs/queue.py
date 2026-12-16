import sqlite3

from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..models import BackgroundJob

def utc_now():
    """
    Return timezone-naive UTC time for SQLite.
    """

    return datetime.now(timezone.utc).replace(
        tzinfo=None
    )

def enqueue_job(
    db: Session,
    job_type: str,
    payload: dict,
    created_by: int | None = None,
    max_attempts: int = 3,
    resource_type: str | None = None,
    resource_id: str | None = None
):

    if max_attempts < 1:
        raise ValueError(
            "max_attempts must be at least 1."
        )

    job = BackgroundJob(
        job_type=job_type,
        payload=payload,
        resource_type=resource_type,
        resource_id=resource_id,
        status="queued",
        stage="waiting_for_worker",
        progress=0,
        attempts=0,
        max_attempts=max_attempts,
        available_at=utc_now(),
        created_by=created_by
    )

    db.add(job)

    db.flush()

    return job

def update_job_progress(
    job_id: int,
    progress: int,
    stage: str,
    worker_id: str,
    lease_seconds: int = 1800,
    db: Session | None = None,
):

    from ..database import SessionLocal

    if not 0 <= progress <= 100:
        raise ValueError(
            "Progress must be between 0 and 100."
        )

    owns_session = db is None
    if db is None:
        db = SessionLocal()

    try:

        job = db.get(
            BackgroundJob,
            job_id
        )

        if (
            job is None
            or job.status != "running"
            or job.locked_by != worker_id
        ):
            return False

        job.progress = progress
        job.stage = stage

        job.lease_expires_at = (
            utc_now()
            + timedelta(seconds=lease_seconds)
        )

        job.updated_at = utc_now()

        db.commit()

        return True

    finally:
        if owns_session:
            db.close()


def renew_job_lease(
    job_id: int,
    worker_id: str,
    lease_seconds: int = 1800,
) -> bool:
    from ..database import SessionLocal

    db = SessionLocal()
    try:
        job = db.get(BackgroundJob, job_id)
        if (
            job is None
            or job.status != "running"
            or job.locked_by != worker_id
        ):
            return False
        now = utc_now()
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        job.updated_at = now
        db.commit()
        return True
    finally:
        db.close()

def claim_next_job(
    worker_id: str,
    lease_seconds: int = 1800
):

    from ..database import engine

    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise RuntimeError(
            "SQLite 3.35 or newer is required for atomic job claiming."
        )

    now = utc_now()

    lease_expiry = (
        now + timedelta(seconds=lease_seconds)
    )

    with engine.begin() as connection:

        # First mark abandoned jobs that have
        # exhausted all allowed attempts as failed.
        connection.execute(
            text("""
                UPDATE documents

                SET status = 'failed'

                WHERE id IN (

                    SELECT CAST(resource_id AS INTEGER)

                    FROM background_jobs

                    WHERE resource_type = 'document'

                    AND status = 'running'

                    AND lease_expires_at <= :now

                    AND attempts >= max_attempts
                )

                AND status = 'processing'
            """),
            {"now": now}
        )

        connection.execute(
            text("""
                UPDATE background_jobs

                SET
                    status = 'failed',
                    stage = 'lease_expired',
                    last_error = 'Worker lease expired after maximum attempts',
                    finished_at = :now,
                    updated_at = :now,
                    locked_by = NULL,
                    lease_expires_at = NULL

                WHERE status = 'running'

                AND lease_expires_at <= :now

                AND attempts >= max_attempts
            """),
            {"now": now}
        )

        # Atomically claim one eligible job.
        result = connection.execute(
            text("""
                UPDATE background_jobs

                SET
                    status = 'running',
                    attempts = attempts + 1,
                    stage = 'starting',
                    locked_by = :worker_id,
                    lease_expires_at = :lease_expiry,
                    started_at = COALESCE(started_at, :now),
                    updated_at = :now,
                    last_error = NULL

                WHERE id = (

                    SELECT id

                    FROM background_jobs

                    WHERE attempts < max_attempts

                    AND (

                        (
                            status = 'queued'
                            AND available_at <= :now
                        )

                        OR

                        (
                            status = 'running'
                            AND lease_expires_at <= :now
                        )

                    )

                    ORDER BY available_at, created_at, id

                    LIMIT 1
                )

                RETURNING id
            """),
            {
                "worker_id": worker_id,
                "lease_expiry": lease_expiry,
                "now": now
            }
        ).first()

        if result is None:
            return None

        return int(result[0])