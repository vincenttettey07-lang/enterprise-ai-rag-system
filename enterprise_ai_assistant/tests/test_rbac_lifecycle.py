from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models import (
    CustomRole,
    Permission,
    RolePermission,
    User,
    Document,
    DocumentContent,
    DocumentChunk,
    DocumentAsset,
    Department,
    DocumentDepartmentAccess,
    DocumentRoleAccess,
    BackgroundJob,
)
from backend.rbac import seed_rbac
from backend.auth.dependencies import get_user_permission_codes
from backend.rag.permissions import apply_document_access_filter
import backend.worker as worker
import backend.database as database
import backend.ingestion.pipeline as pipeline
import backend.ingestion.vision as vision
from backend.jobs.queue import renew_job_lease, update_job_progress
from backend.ingestion.pipeline import process_document_pipeline


def create_database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    return engine, session


def test_rbac_seed_is_idempotent_and_employee_role_searches():
    engine, db = create_database()
    try:
        seed_rbac(db)
        seed_rbac(db)

        role = db.query(CustomRole).filter(CustomRole.name == "Employee").one()
        employee = User(
            full_name="Employee",
            email="employee@test.local",
            hashed_password="test",
            role="employee",
            custom_role_id=role.id,
            is_active=True,
        )
        db.add(employee)
        db.commit()

        assert "knowledge.search" in get_user_permission_codes(db, employee)
        assert db.query(Permission).count() == 10
        assert db.query(RolePermission).filter(
            RolePermission.role_id == role.id
        ).count() == 1
    finally:
        db.close()
        engine.dispose()


def test_inactive_role_grants_no_permissions():
    engine, db = create_database()
    try:
        seed_rbac(db)
        role = db.query(CustomRole).filter(CustomRole.name == "Employee").one()
        role.is_active = False

        employee = User(
            full_name="Inactive Role Employee",
            email="inactive-role@test.local",
            hashed_password="test",
            role="employee",
            custom_role_id=role.id,
            is_active=True,
        )
        db.add(employee)
        db.commit()

        assert get_user_permission_codes(db, employee) == set()
    finally:
        db.close()
        engine.dispose()


def test_current_document_lifecycle_rules_are_persisted():
    engine, db = create_database()
    try:
        admin = User(
            full_name="Admin",
            email="admin@test.local",
            hashed_password="test",
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.flush()

        old = Document(
            original_filename="policy.pdf",
            stored_filename="old.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=100,
            status="ready",
            visibility="all_employees",
            uploaded_by=admin.id,
            document_group_id="group-1",
            version_number=1,
            is_current=True,
            is_deleted=False,
            sha256_hash="a" * 64,
        )
        replacement = Document(
            original_filename="policy.pdf",
            stored_filename="replacement.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=120,
            status="uploaded",
            visibility="all_employees",
            uploaded_by=admin.id,
            document_group_id="group-1",
            version_number=2,
            is_current=False,
            is_deleted=False,
            sha256_hash="b" * 64,
        )
        db.add_all([old, replacement])
        db.commit()

        assert replacement.is_current is False
        assert old.is_current is True
    finally:
        db.close()
        engine.dispose()


def test_role_and_combined_document_access_rules():
    engine, db = create_database()
    try:
        department = Department(name="Finance", code="FIN")
        role = CustomRole(
            name="Finance analyst",
            is_active=True,
            is_system_role=False,
        )
        db.add_all([department, role])
        db.flush()

        admin = User(
            full_name="Admin",
            email="admin-access@test.local",
            hashed_password="test",
            role="admin",
            is_active=True,
        )
        role_employee = User(
            full_name="Analyst",
            email="analyst@test.local",
            hashed_password="test",
            role="employee",
            department_id=department.id,
            custom_role_id=role.id,
            is_active=True,
        )
        department_only = User(
            full_name="Other Analyst",
            email="other-analyst@test.local",
            hashed_password="test",
            role="employee",
            department_id=department.id,
            is_active=True,
        )
        db.add_all([admin, role_employee, department_only])
        db.flush()

        role_doc = Document(
            original_filename="role.pdf",
            stored_filename="role.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=100,
            status="ready",
            visibility="selected_roles",
            uploaded_by=admin.id,
            document_group_id="role-group",
            sha256_hash="c" * 64,
        )
        combined_doc = Document(
            original_filename="combined.pdf",
            stored_filename="combined.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=100,
            status="ready",
            visibility="departments_and_roles",
            uploaded_by=admin.id,
            document_group_id="combined-group",
            sha256_hash="d" * 64,
        )
        deleted_doc = Document(
            original_filename="deleted.pdf",
            stored_filename="deleted.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=100,
            status="ready",
            visibility="all_employees",
            uploaded_by=admin.id,
            document_group_id="deleted-group",
            is_deleted=True,
            is_current=False,
            sha256_hash="e" * 64,
        )
        db.add_all([role_doc, combined_doc, deleted_doc])
        db.flush()
        db.add_all([
            DocumentRoleAccess(document_id=role_doc.id, role_id=role.id),
            DocumentDepartmentAccess(document_id=combined_doc.id, department_id=department.id),
            DocumentRoleAccess(document_id=combined_doc.id, role_id=role.id),
        ])
        db.commit()

        analyst_docs = apply_document_access_filter(
            db.query(Document), role_employee
        ).all()
        assert {document.id for document in analyst_docs} == {role_doc.id, combined_doc.id}

        department_docs = apply_document_access_filter(
            db.query(Document), department_only
        ).all()
        assert department_docs == []

        admin_docs = apply_document_access_filter(
            db.query(Document), admin
        ).all()
        assert {document.id for document in admin_docs} == {role_doc.id, combined_doc.id}
    finally:
        db.close()
        engine.dispose()


def test_stale_worker_cannot_complete_reclaimed_job(monkeypatch):
    engine, db = create_database()
    try:
        job = BackgroundJob(
            job_type="document.ingest",
            payload={"document_id": 1},
            status="running",
            stage="processing",
            progress=50,
            attempts=2,
            max_attempts=3,
            available_at=datetime.now(timezone.utc).replace(tzinfo=None),
            locked_by="new-worker",
        )
        db.add(job)
        db.commit()
        job_id = job.id
        db.close()

        TestSession = sessionmaker(bind=engine)
        monkeypatch.setattr(worker, "SessionLocal", TestSession)
        monkeypatch.setattr(database, "SessionLocal", TestSession)

        assert renew_job_lease(job_id, "stale-worker") is False
        assert update_job_progress(job_id, 60, "stale-stage", "stale-worker") is False
        assert renew_job_lease(job_id, "new-worker") is True
        assert update_job_progress(job_id, 60, "current-stage", "new-worker") is True
        worker.complete_job(job_id, "stale-worker")

        check = TestSession()
        saved_job = check.get(BackgroundJob, job_id)
        assert saved_job.status == "running"
        assert saved_job.locked_by == "new-worker"

        worker.complete_job(job_id, "new-worker")
        check.expire_all()
        saved_job = check.get(BackgroundJob, job_id)
        assert saved_job.status == "succeeded"
        assert saved_job.locked_by is None
        check.close()
    finally:
        engine.dispose()


def test_deleted_document_cannot_start_ingestion():
    engine, db = create_database()
    try:
        admin = User(
            full_name="Admin",
            email="deleted-doc-admin@test.local",
            hashed_password="test",
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.flush()
        document = Document(
            original_filename="deleted.txt",
            stored_filename="deleted.txt",
            file_type="txt",
            mime_type="text/plain",
            file_size_bytes=100,
            status="uploaded",
            visibility="all_employees",
            uploaded_by=admin.id,
            document_group_id="deleted-ingestion",
            is_deleted=True,
            is_current=False,
            sha256_hash="f" * 64,
        )
        db.add(document)
        db.commit()

        try:
            process_document_pipeline(
                document.id,
                db,
                report_progress=lambda *_: None,
            )
        except ValueError as exc:
            assert str(exc) == "Deleted documents cannot be processed."
        else:
            raise AssertionError("Deleted document unexpectedly entered ingestion.")
    finally:
        db.close()
        engine.dispose()


def test_failed_ingestion_removes_committed_extraction_records(
    tmp_path,
    monkeypatch,
):
    engine, db = create_database()
    try:
        admin = User(
            full_name="Admin",
            email="failed-ingestion-admin@test.local",
            hashed_password="test",
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.flush()
        document = Document(
            original_filename="failed.txt",
            stored_filename="failed.txt",
            file_type="txt",
            mime_type="text/plain",
            file_size_bytes=100,
            status="uploaded",
            visibility="all_employees",
            uploaded_by=admin.id,
            document_group_id="failed-ingestion",
            is_deleted=False,
            is_current=True,
            sha256_hash="e" * 64,
        )
        db.add(document)
        db.commit()

        stored_file = tmp_path / document.stored_filename
        stored_file.write_text("A document that will fail indexing.")
        monkeypatch.setattr(pipeline, "UPLOAD_DIR", tmp_path)
        monkeypatch.setattr(pipeline, "is_vision_enabled", lambda: False)
        monkeypatch.setattr(
            pipeline,
            "extract_document",
            lambda *_: (
                [{
                    "content_type": "text",
                    "content_text": "A document that will fail indexing.",
                    "page_number": None,
                    "source_label": "Text document",
                }],
                [],
            ),
        )

        def fail_indexing(**_):
            raise RuntimeError("index unavailable")

        monkeypatch.setattr(pipeline, "index_document_chunks", fail_indexing)

        def commit_progress(*_):
            db.commit()
            return True

        try:
            process_document_pipeline(
                document.id,
                db,
                report_progress=commit_progress,
            )
        except RuntimeError as exc:
            assert str(exc) == "index unavailable"
        else:
            raise AssertionError("Ingestion unexpectedly completed.")

        assert db.query(DocumentContent).filter(
            DocumentContent.document_id == document.id
        ).count() == 0
        assert db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document.id
        ).count() == 0
    finally:
        db.close()
        engine.dispose()


def test_vision_failure_does_not_block_pdf_text_ingestion(
    tmp_path,
    monkeypatch,
):
    engine, db = create_database()
    try:
        admin = User(
            full_name="Admin",
            email="vision-failure-admin@test.local",
            hashed_password="test",
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.flush()
        document = Document(
            original_filename="policy.pdf",
            stored_filename="policy.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=100,
            status="uploaded",
            visibility="all_employees",
            uploaded_by=admin.id,
            document_group_id="vision-failure",
            is_deleted=False,
            is_current=True,
            sha256_hash="f" * 64,
        )
        db.add(document)
        db.commit()

        (tmp_path / document.stored_filename).write_bytes(b"%PDF-1.4")
        image_dir = tmp_path / "extracted_images"
        image_path = image_dir / str(document.id) / "page.png"
        image_path.parent.mkdir(parents=True)
        image_path.write_bytes(b"image")

        monkeypatch.setattr(pipeline, "UPLOAD_DIR", tmp_path)
        monkeypatch.setattr(pipeline, "EXTRACTED_IMAGE_DIR", image_dir)
        monkeypatch.setattr(pipeline, "is_vision_enabled", lambda: True)
        monkeypatch.setattr(
            pipeline,
            "extract_document",
            lambda *_: (
                [{
                    "content_type": "text",
                    "content_text": "The policy text is searchable.",
                    "page_number": 1,
                    "source_label": "PDF page 1",
                }],
                [{
                    "stored_filename": f"{document.id}/page.png",
                    "mime_type": "image/png",
                    "page_number": 1,
                    "ocr_text": "",
                }],
            ),
        )

        def fail_vision(_):
            raise RuntimeError("vision provider unavailable")

        monkeypatch.setattr(vision, "describe_image", fail_vision)
        monkeypatch.setattr(
            pipeline,
            "index_document_chunks",
            lambda **kwargs: len(kwargs["chunks"]),
        )

        def commit_progress(*_):
            db.commit()
            return True

        result = process_document_pipeline(
            document.id,
            db,
            report_progress=commit_progress,
        )

        db.refresh(document)
        assert result["status"] == "ready"
        assert document.status == "ready"
        assert db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document.id
        ).count() > 0
        asset = db.query(DocumentAsset).filter(
            DocumentAsset.document_id == document.id
        ).one()
        assert asset.visual_description is None
    finally:
        db.close()
        engine.dispose()


def test_deleted_document_job_is_not_retried(monkeypatch):
    engine, db = create_database()
    try:
        admin = User(
            full_name="Admin",
            email="deleted-job-admin@test.local",
            hashed_password="test",
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.flush()
        document = Document(
            original_filename="deleted.txt",
            stored_filename="deleted-job.txt",
            file_type="txt",
            mime_type="text/plain",
            file_size_bytes=100,
            status="uploaded",
            visibility="all_employees",
            uploaded_by=admin.id,
            document_group_id="deleted-job",
            is_deleted=True,
            is_current=False,
            sha256_hash="1" * 64,
        )
        db.add(document)
        db.flush()
        job = BackgroundJob(
            job_type="document.ingest",
            payload={"document_id": document.id},
            status="running",
            stage="processing",
            progress=20,
            attempts=1,
            max_attempts=3,
            available_at=datetime.now(timezone.utc).replace(tzinfo=None),
            locked_by="worker",
            resource_type="document",
            resource_id=str(document.id),
        )
        db.add(job)
        db.commit()
        job_id = job.id
        db.close()

        TestSession = sessionmaker(bind=engine)
        monkeypatch.setattr(worker, "SessionLocal", TestSession)
        worker.fail_or_retry_job(
            job_id,
            RuntimeError("document deleted"),
            "worker",
        )

        check = TestSession()
        saved_job = check.get(BackgroundJob, job_id)
        assert saved_job.status == "failed"
        assert saved_job.stage == "resource_deleted"
        assert saved_job.finished_at is not None
        check.close()
    finally:
        engine.dispose()
