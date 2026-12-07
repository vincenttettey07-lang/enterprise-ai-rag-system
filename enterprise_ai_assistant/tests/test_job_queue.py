from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.database as database

from backend.database import Base

from backend.models import BackgroundJob

from backend.jobs.queue import (
    enqueue_job,
    claim_next_job
)

def test_job_can_be_enqueued_and_claimed(monkeypatch):

    # Create an isolated in-memory database.
    test_engine = create_engine(
        "sqlite://",

        connect_args={
            "check_same_thread": False
        },

        poolclass=StaticPool
    )

    Base.metadata.create_all(
        bind=test_engine
    )

    # Make the queue use the test database.
    monkeypatch.setattr(
        database,
        "engine",
        test_engine
    )

    TestSession = sessionmaker(
        bind=test_engine
    )

    db = TestSession()

    try:

        # Add a new job.
        job = enqueue_job(
            db=db,
            job_type="document.ingest",
            payload={
                "document_id": 1
            },
            max_attempts=3
        )

        db.commit()

        job_id = job.id

        # Claim the job.
        claimed_id = claim_next_job(
            worker_id="test-worker"
        )

        assert claimed_id == job_id

        db.expire_all()

        saved_job = db.get(
            BackgroundJob,
            job_id
        )

        assert saved_job.status == "running"

        assert saved_job.attempts == 1

        assert saved_job.locked_by == "test-worker"

    finally:

        db.close()

        test_engine.dispose()