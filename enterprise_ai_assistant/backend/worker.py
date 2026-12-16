import logging
import os
import time
import uuid
import threading

from datetime import timedelta

from .database import SessionLocal

from .models import BackgroundJob, Document

from .jobs.queue import (
    claim_next_job,
    update_job_progress,
    renew_job_lease,
    utc_now
)

from .ingestion.pipeline import (
    process_document_pipeline
)

from .logging_config import configure_logging

configure_logging()

logger = logging.getLogger(
    "enterprise.worker"
)

POLL_INTERVAL = float(
    os.getenv("WORKER_POLL_INTERVAL", "2")
)

def complete_job(job_id: int, worker_id: str):

    db = SessionLocal()

    try:

        job = db.get(
            BackgroundJob,
            job_id
        )

        if job is None:
            return
        if job.status != "running" or job.locked_by != worker_id:
            return

        job.status = "succeeded"
        job.stage = "completed"
        job.progress = 100
        job.finished_at = utc_now()
        job.updated_at = utc_now()

        job.locked_by = None
        job.lease_expires_at = None

        db.commit()

    finally:
        db.close()

def fail_or_retry_job(
    job_id: int,
    error: Exception,
    worker_id: str,
):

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
            return

        # Store only a safe error description.
        job.last_error = type(error).__name__

        now = utc_now()

        job.updated_at = now

        job.locked_by = None
        job.lease_expires_at = None

        if job.resource_type == "document" and job.resource_id:
            document = db.get(Document, int(job.resource_id))
            if document is not None and document.is_deleted:
                job.status = "failed"
                job.stage = "resource_deleted"
                job.finished_at = now
                db.commit()
                return

        if job.attempts < job.max_attempts:

            # Exponential backoff:
            # 5 seconds, 10 seconds, 20 seconds...
            delay_seconds = min(
                5 * (2 ** (job.attempts - 1)),
                300
            )

            job.status = "queued"

            job.stage = "retry_scheduled"

            job.available_at = (
                now + timedelta(
                    seconds=delay_seconds
                )
            )

            logger.warning(
                "job_retry_scheduled",
                extra={
                    "operation": job.job_type,
                    "request_id": str(job.id),
                    "error_type": type(error).__name__
                }
            )

        else:

            job.status = "failed"

            job.stage = "failed"

            job.finished_at = now

            if (
                job.resource_type == "document"
                and job.resource_id
            ):

                document = db.get(
                    Document,
                    int(job.resource_id)
                )

                if document and document.status == "processing":
                    document.status = "failed"

            logger.error(
                "job_failed_after_max_attempts",
                extra={
                    "operation": job.job_type,
                    "request_id": str(job.id),
                    "error_type": type(error).__name__
                }
            )

        db.commit()

    finally:
        db.close()

def execute_job(job_id: int, worker_id: str):

    db = SessionLocal()

    try:

        job = db.get(
            BackgroundJob,
            job_id
        )

        if job is None:
            raise ValueError(
                "Background job does not exist."
            )

        job_type = job.job_type

        payload = dict(job.payload)

    finally:
        db.close()

    logger.info(
        "job_started",
        extra={
            "request_id": str(job_id),
            "operation": job_type
        }
    )

    if job_type == "document.ingest":

        document_id = int(
            payload["document_id"]
        )

        db = SessionLocal()
        lease_stop = threading.Event()

        def renew_lease() -> None:
            while not lease_stop.wait(60):
                try:
                    renewed = renew_job_lease(
                        job_id=job_id,
                        worker_id=worker_id,
                        lease_seconds=1800,
                    )
                    if not renewed:
                        logger.warning(
                            "job_lease_renewal_rejected",
                            extra={
                                "request_id": str(job_id),
                                "operation": "document.ingest",
                            },
                        )
                except Exception:
                    logger.exception(
                        "job_lease_renewal_failed",
                        extra={
                            "request_id": str(job_id),
                            "operation": "document.ingest",
                        },
                    )

        heartbeat = threading.Thread(
            target=renew_lease,
            name=f"job-{job_id}-lease-heartbeat",
            daemon=True,
        )
        heartbeat.start()

        try:

            result = process_document_pipeline(
                document_id=document_id,
                db=db,

                report_progress=lambda progress, stage: (
                    update_job_progress(
                        job_id,
                        progress,
                        stage,
                        worker_id,
                        db=db,
                    )
                )
            )

            logger.info(
                "document_ingestion_completed",
                extra={
                    "request_id": str(job_id),
                    "operation": "document.ingest"
                }
            )

            return result

        finally:
            lease_stop.set()
            heartbeat.join(timeout=2)
            db.close()

    else:

        raise ValueError(
            f"Unsupported job type: {job_type}"
        )

def run_worker():

    worker_id = (
        f"worker-{uuid.uuid4().hex[:12]}"
    )

    logger.info(
        "worker_started",
        extra={
            "request_id": worker_id,
            "operation": "worker.start"
        }
    )

    while True:

        try:

            # Look for one pending job.
            job_id = claim_next_job(
                worker_id=worker_id,
                lease_seconds=1800
            )

            # Sleep when the queue is empty.
            if job_id is None:

                time.sleep(
                    POLL_INTERVAL
                )

                continue

            try:

                execute_job(job_id, worker_id)

                complete_job(job_id, worker_id)

            except Exception as exc:

                logger.exception(
                    "background_job_execution_failed",
                    extra={
                        "request_id": str(job_id),
                        "error_type": type(exc).__name__
                    }
                )

                fail_or_retry_job(
                    job_id,
                    exc,
                    worker_id,
                )

        except KeyboardInterrupt:

            logger.info(
                "worker_stopped",
                extra={
                    "request_id": worker_id,
                    "operation": "worker.stop"
                }
            )

            break

        except Exception:

            logger.exception(
                "worker_loop_error",
                extra={
                    "request_id": worker_id,
                    "operation": "worker.loop"
                }
            )

            time.sleep(5)

if __name__ == "__main__":
    run_worker()