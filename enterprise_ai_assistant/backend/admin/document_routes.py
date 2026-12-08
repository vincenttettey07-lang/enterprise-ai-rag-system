import os   
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import re
import uuid
import zipfile 
from ..models import BackgroundJob
from ..jobs.queue import enqueue_job
from fastapi import Body, Request
from ..rag.vector_store import get_collection
from ..observability import record_audit_event
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status
)
import logging
import shutil
from fastapi import Request
from ..observability import record_audit_event
from ..models import (
    Document,
    DocumentContent,
    DocumentAsset,
    DocumentChunk,
    User,
    DocumentDepartmentAccess,
    Department,
    DocumentRoleAccess,
    CustomRole,
)

from ..ingestion.chunking import split_into_chunks
from ..ingestion.extractors import extract_document
from sqlalchemy.orm import Session
from ..ingestion.vision import describe_image
from ..rag.indexing import index_document_chunks
from ..rag.vector_store import get_collection
from ..database     import get_db
from ..models import Document, User
from ..schemas import DocumentRead, DocumentPermissionsUpdate
from ..auth.dependencies import require_admin

router = APIRouter(
    prefix="/admin/documents",
    tags=["Document Management"]
)
# Project storage location
PROJECT_ROOT = Path(__file__).resolve().parents[2]

UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"

EXTRACTED_IMAGE_DIR = (
    PROJECT_ROOT / "data" / "extracted_images"
)

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Maximum upload size: 20 MB
MAX_UPLOAD_SIZE = 20 * 1024 * 1024


# Supported file formats and their MIME types
SUPPORTED_FILES = {
    ".pdf": "application/pdf",

    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",

    ".txt": "text/plain",

    ".png": "image/png",

    ".jpg": "image/jpeg",

    ".jpeg": "image/jpeg",

    ".webp": "image/webp",

    ".tif": "image/tiff",

    ".tiff": "image/tiff" 
}


def validate_file_content(file_path: Path, extension: str):
    """
    Check whether the uploaded file's content matches its extension.
    """
    with file_path.open("rb") as uploaded_file:
        header = uploaded_file.read(1024)

    # PDF validation
    if extension == ".pdf":
        # PDF readers require the header to occur within the first 1024 bytes.
        valid = b"%PDF-" in header

    # PNG validation
    elif extension == ".png":
        valid = header.startswith(b"\x89PNG\r\n\x1a\n")

    # JPEG validation
    elif extension in [".jpg", ".jpeg"]:
        valid = header.startswith(b"\xff\xd8\xff")

    # WEBP validation
    elif extension == ".webp":
        valid = (
            header[:4]==b"RIFF"
            and header[8:12]==b"WEBP"
        )

    #TIFF validation
    elif extension in [".tif",".tiff"]:
        valid = header[:4] in [b"II*\x00",b"MM\x00*"]

    #Word document validation
    elif extension == ".docx":
        try:
            with zipfile.ZipFile(file_path) as archive:
                contents = set(archive.namelists())

                valid = (
                    "[Content_Types].xml" in contents
                    and "word/document.xml" in contents
                )

        except zipfile.BadZipFile:
            valid = False

    # Text file validation
    elif extension == ".txt":
        try:
            with file_path.open(
                "r",
                encoding="utf-8-sig"
            ) as text_file:

                while text_file.read(1024*1024):
                    pass
            valid = True

        except UnicodeDecodeError:
            valid = False

    else:
        valid = False

    if not valid:
        raise HTTPException(
            status_code=400,
            detail="The file content does not match its file extension."
        )

@router.post(
    "",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED
)
def upload_document(
    http_request: Request,
    file: UploadFile = File(...),
    visibility: str = Form("all_employees"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    department_ids: list[int] = Form(default=[]),
    role_ids: list[int] = Form(default=[]),
):
    #1. Validate visibility 
    if visibility not in [
        "all_employees",
        "admin_only",
        "selected_departments",
        "selected_roles",
        "departments_and_roles"
    ]:

        raise HTTPException(
            status_code=400,
            detail="Invalid document visibility."
        )

    if visibility in ("selected_departments", "departments_and_roles"):

        if not department_ids:

            raise HTTPException(
                status_code=400,
                detail="Select at least one department."
            )

        if len(department_ids) != len(set(department_ids)):

            raise HTTPException(
                status_code=400,
                detail="Duplicate department IDs are not allowed."
            )

        departments = (
            db.query(Department)
            .filter(
                Department.id.in_(department_ids),
                Department.is_active.is_(True)
            )
            .all()
        )

        if len(departments) != len(department_ids):

            raise HTTPException(
                status_code=400,
                detail="One or more departments are invalid or inactive."
            )

    elif department_ids:

        raise HTTPException(
            status_code=400,
            detail=(
                "Department IDs are only allowed "
                "for department-based visibility."
            )
        )

    if visibility in ("selected_roles", "departments_and_roles"):
        if not role_ids:
            raise HTTPException(status_code=400, detail="Select at least one custom role.")
        if len(role_ids) != len(set(role_ids)):
            raise HTTPException(status_code=400, detail="Duplicate role IDs are not allowed.")
        roles = db.query(CustomRole).filter(
            CustomRole.id.in_(role_ids),
            CustomRole.is_active.is_(True),
        ).all()
        if len(roles) != len(role_ids):
            raise HTTPException(status_code=400, detail="One or more roles are invalid or inactive.")
    elif role_ids:
        raise HTTPException(
            status_code=400,
            detail="Role IDs are only allowed for role-based visibility.",
        )

    
    #2. Check the filename
    if not file.filename:
        raise HTTPException(
            status_code= 400,
            detail= "A filename is required."
        )

    # Remove dirrectory componenets and control characters
    original_filename = file.filename.replace("\\", "/").split("/")[-1]
    original_filename = re.sub(r"[\x00-\x1f\x7f]", "", original_filename).strip()


    if not original_filename or  len(original_filename) > 255:
        raise HTTPException(
            status_code=400,
            detail="Invalid filename."
        )

    # 3. Identify the extension
    extension = Path(original_filename).suffix.lower()

    if extension not in SUPPORTED_FILES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format."
        )

    # 4. Generate a unique filename
    stored_filename = f"{uuid.uuid4().hex}{extension}"

    temporary_path = UPLOAD_DIR / f".{uuid.uuid4().hex}.uploading"

    final_path = UPLOAD_DIR / stored_filename

    total_size = 0
    sha256_hash = None

    try:

        #5. Save the upload in small chunks
        with temporary_path.open("xb") as destination:

            while True:

                chunk = file.file.read(1024*1024)

                if not chunk:
                    break
                total_size += len(chunk)

                #Enforce the upload limit
                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File exceeds the 20 MB upload limit."
                    )
                destination.write(chunk)

            if total_size == 0:
                raise HTTPException(
                    status_code=400,
                    detail="Empty files cannot be uploaded."
                )

            # 6. Validate the actual file content
            validate_file_content(temporary_path, extension)

            sha256_hash = hashlib.sha256(
                temporary_path.read_bytes()
            ).hexdigest()

            duplicate = (
                db.query(Document)
                .filter(
                    Document.sha256_hash == sha256_hash,
                    Document.is_deleted.is_(False),
                )
                .first()
            )
            if duplicate:
                raise HTTPException(
                    status_code=409,
                    detail="This file has already been uploaded.",
                )

            # 7. Move the validated file to permanent storage
            os.replace(temporary_path, final_path)

            # 8. Create the database record
            new_document = Document(
                original_filename=original_filename,
                stored_filename=stored_filename,
                file_type=extension.lstrip("."),
                mime_type=SUPPORTED_FILES[extension],
                file_size_bytes=total_size,
                status="uploaded",
                visibility=visibility,
                uploaded_by=admin.id,
                document_group_id=str(uuid.uuid4()),
                version_number=1,
                is_current=True,
                is_deleted=False,
                sha256_hash=sha256_hash,
            ) 

            db.add(new_document)

            # Make sure the document receives its database ID.
            db.flush()

            if visibility in ("selected_departments", "departments_and_roles"):

                for department_id in department_ids:

                    db.add(
                        DocumentDepartmentAccess(
                            document_id=new_document.id,
                            department_id=department_id
                        )
                    )

            if visibility in ("selected_roles", "departments_and_roles"):
                for role_id in role_ids:
                    db.add(DocumentRoleAccess(
                        document_id=new_document.id,
                        role_id=role_id,
                    ))

            # Record the upload event.
            record_audit_event(
                db=db,
                actor_user_id=admin.id,
                request_id=getattr(
                    http_request.state,
                    "request_id",
                    None
                ),
                action="document.uploaded",
                outcome="success",
                resource_type="document",
                resource_id=str(new_document.id),
                details={
                    "file_type": new_document.file_type,
                    "file_size_bytes": new_document.file_size_bytes,
                    "visibility": new_document.visibility
                }
            )

            db.commit()
            db.refresh(new_document)

            return new_document
    except Exception:
        db.rollback()

        # Remove partially saved files if something fails
        if final_path.exists():
            final_path.unlink()

        raise 

    finally:
        # Remove any temporary uploaded file
        if temporary_path.exists():
            temporary_path.unlink()


@router.get(
    "",
    response_model=list[DocumentRead]
)
def list_documents(
    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):
    documents = (
        db.query(Document)
        .filter(
            Document.is_deleted.is_(False),
            Document.is_current.is_(True),
        )
        .order_by(Document.created_at.desc())
        .all()
    )

    return documents


@router.get("/{document_id}/versions")
def document_version_history(
    document_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    versions = (
        db.query(Document)
        .filter(
            Document.document_group_id == document.document_group_id,
        )
        .order_by(Document.version_number.desc())
        .all()
    )
    return {
        "document_group_id": document.document_group_id,
        "versions": [
            {
                "id": version.id,
                "original_filename": version.original_filename,
                "version_number": version.version_number,
                "status": version.status,
                "is_current": version.is_current,
                "is_deleted": version.is_deleted,
                "deleted_at": version.deleted_at,
                "sha256_hash": version.sha256_hash,
                "created_at": version.created_at,
            }
            for version in versions
        ],
    }


@router.post("/{document_id}/replace", status_code=202)
def replace_document(
    document_id: int,
    http_request: Request,
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    previous = db.get(Document, document_id)
    if previous is None or previous.is_deleted:
        raise HTTPException(status_code=404, detail="Document not found.")

    if not file.filename:
        raise HTTPException(status_code=400, detail="A filename is required.")
    original_filename = file.filename.replace("\\", "/").split("/")[-1]
    original_filename = re.sub(r"[\x00-\x1f\x7f]", "", original_filename).strip()
    extension = Path(original_filename).suffix.lower()
    if extension not in SUPPORTED_FILES:
        raise HTTPException(status_code=400, detail="Unsupported file format.")

    stored_filename = f"{uuid.uuid4().hex}{extension}"
    temporary_path = UPLOAD_DIR / f".{uuid.uuid4().hex}.uploading"
    final_path = UPLOAD_DIR / stored_filename
    total_size = 0
    try:
        with temporary_path.open("xb") as destination:
            while True:
                chunk = file.file.read(1024 * 1024)
                if not chunk:
                    break
                total_size += len(chunk)
                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(status_code=413, detail="File exceeds the 20 MB upload limit.")
                destination.write(chunk)
        if total_size == 0:
            raise HTTPException(status_code=400, detail="Empty files cannot be uploaded.")
        validate_file_content(temporary_path, extension)
        sha256_hash = hashlib.sha256(temporary_path.read_bytes()).hexdigest()

        duplicate = db.query(Document).filter(
            Document.sha256_hash == sha256_hash,
            Document.is_deleted.is_(False),
        ).first()
        if duplicate:
            raise HTTPException(status_code=409, detail="This file has already been uploaded.")

        os.replace(temporary_path, final_path)
        latest_version = (
            db.query(Document)
            .filter(Document.document_group_id == previous.document_group_id)
            .order_by(Document.version_number.desc())
            .first()
        )
        replacement = Document(
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_type=extension.lstrip("."),
            mime_type=SUPPORTED_FILES[extension],
            file_size_bytes=total_size,
            status="uploaded",
            visibility=previous.visibility,
            uploaded_by=admin.id,
            document_group_id=previous.document_group_id,
            version_number=(latest_version.version_number + 1),
            is_current=False,
            is_deleted=False,
            sha256_hash=sha256_hash,
        )
        db.add(replacement)
        db.flush()

        department_access = db.query(DocumentDepartmentAccess).filter(
            DocumentDepartmentAccess.document_id == previous.id
        ).all()
        for access in department_access:
            db.add(DocumentDepartmentAccess(
                document_id=replacement.id,
                department_id=access.department_id,
            ))
        role_access = db.query(DocumentRoleAccess).filter(
            DocumentRoleAccess.document_id == previous.id
        ).all()
        for access in role_access:
            db.add(DocumentRoleAccess(
                document_id=replacement.id,
                role_id=access.role_id,
            ))

        job = enqueue_job(
            db=db,
            job_type="document.ingest",
            payload={"document_id": replacement.id},
            created_by=admin.id,
            max_attempts=3,
            resource_type="document",
            resource_id=str(replacement.id),
        )
        record_audit_event(
            db=db,
            actor_user_id=admin.id,
            request_id=getattr(http_request.state, "request_id", None),
            action="document.replaced",
            outcome="success",
            resource_type="document",
            resource_id=str(replacement.id),
            details={
                "previous_document_id": previous.id,
                "version_number": replacement.version_number,
            },
        )
        db.commit()
        db.refresh(replacement)
        return {
            "message": "Document replacement queued. The previous version remains current until processing succeeds.",
            "document_id": replacement.id,
            "previous_document_id": previous.id,
            "job_id": job.id,
            "version_number": replacement.version_number,
        }
    except Exception:
        db.rollback()
        if final_path.exists():
            final_path.unlink()
        raise
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


@router.post("/{document_id}/delete")
def soft_delete_document_group(
    document_id: int,
    http_request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    deleted_at = datetime.now(timezone.utc)
    versions = db.query(Document).filter(
        Document.document_group_id == document.document_group_id,
        Document.is_deleted.is_(False),
    ).all()
    for version in versions:
        version.is_deleted = True
        version.is_current = False
        version.deleted_at = deleted_at

    version_ids = [str(version.id) for version in versions]
    queued_jobs = db.query(BackgroundJob).filter(
        BackgroundJob.resource_type == "document",
        BackgroundJob.resource_id.in_(version_ids),
        BackgroundJob.status == "queued",
    ).all()
    for job in queued_jobs:
        job.status = "failed"
        job.stage = "resource_deleted"
        job.last_error = "Document deleted before processing"
        job.finished_at = deleted_at
        job.updated_at = deleted_at

    record_audit_event(
        db=db,
        actor_user_id=admin.id,
        request_id=getattr(http_request.state, "request_id", None),
        action="document.deleted",
        outcome="success",
        resource_type="document",
        resource_id=str(document.document_group_id),
        details={"deleted_versions": len(versions)},
    )
    db.commit()
    return {"message": "Document version group was soft-deleted.", "deleted_versions": len(versions)}

@router.post(
    "/{document_id}/process",
    status_code=202
)
def enqueue_document_processing(
    document_id: int,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    # 1. Find the document.
    document = (
        db.query(Document)
        .filter(
            Document.id == document_id
        )
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if document.status == "ready":
        raise HTTPException(
            status_code=409,
            detail="This document has already been processed."
        )

    # 2. Check for an existing active ingestion job.
    existing_job = (
        db.query(BackgroundJob)
        .filter(
            BackgroundJob.job_type == "document.ingest",
            BackgroundJob.resource_type == "document",
            BackgroundJob.resource_id == str(document.id),
            BackgroundJob.status.in_([
                "queued",
                "running"
            ])
        )
        .order_by(
            BackgroundJob.created_at.desc()
        )
        .first()
    )

    # Don't create duplicate jobs for the same document.
    if existing_job:

        return {
            "message": "Document processing is already scheduled.",
            "job_id": existing_job.id,
            "job_status": existing_job.status,
            "progress": existing_job.progress
        }

    # 3. Create a background job.
    job = enqueue_job(
        db=db,

        job_type="document.ingest",

        payload={
            "document_id": document.id
        },

        created_by=admin.id,

        max_attempts=3,

        resource_type="document",

        resource_id=str(document.id)
    )

    db.commit()

    return {
        "message": "Document processing has been queued.",

        "document_id": document.id,

        "job_id": job.id,

        "job_status": job.status,

        "progress": job.progress
    }

@router.post("/{document_id}/describe-images")
def describe_document_images(
    document_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):

    # 1. Find the document
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if document.status != "ready":
        raise HTTPException(
            status_code=409,
            detail="Process the document before describing its images."
        )

    # 2. Get the image records
    assets = (
        db.query(DocumentAsset)
        .filter(
            DocumentAsset.document_id == document_id
        )
        .order_by(DocumentAsset.id)
        .all()
    )

    if not assets:
        return {
            "message": "No images were found in this document.",
            "described": 0,
            "failed": 0
        }

    asset_ids = [asset.id for asset in assets]

    described = 0
    failed = 0
    skipped = 0

    image_root = EXTRACTED_IMAGE_DIR.resolve()

    # 3. Process each image
    for asset_id in asset_ids:

        asset = db.get(DocumentAsset, asset_id)

        if asset is None:
            failed += 1
            continue

        # Don't pay to describe an image twice
        if asset.visual_description:
            skipped += 1
            continue

        try:

            image_path = (
                EXTRACTED_IMAGE_DIR
                / asset.stored_filename
            ).resolve()

            # Protect against paths escaping image storage
            if not image_path.is_relative_to(image_root):
                raise ValueError(
                    "Invalid image storage path."
                )

            if not image_path.is_file():
                raise FileNotFoundError(
                    "Extracted image file is missing."
                )

            # 4. Ask the vision model to describe it
            description = describe_image(image_path)

            # 5. Save the description
            asset.visual_description = description

            db.commit()

            described += 1

        except Exception:

            db.rollback()

            failed += 1

            logging.exception(
                "Vision processing failed for image %s",
                asset_id
            )

    return {
        "document_id": document_id,
        "described": described,
        "failed": failed,
        "skipped": skipped
    }


@router.post("/{document_id}/chunk")
def create_document_chunks(
    document_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):

    # 1. Find the original document
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if document.status != "ready":
        raise HTTPException(
            status_code=409,
            detail="Process the document before chunking it."
        )

    # 2. Collect extracted text
    extracted_contents = (
        db.query(DocumentContent)
        .filter(
            DocumentContent.document_id == document_id
        )
        .order_by(DocumentContent.id)
        .all()
    )

    # 3. Collect image descriptions
    extracted_assets = (
        db.query(DocumentAsset)
        .filter(
            DocumentAsset.document_id == document_id
        )
        .order_by(DocumentAsset.id)
        .all()
    )

    # 4. Build a common collection of source information
    source_blocks = []

    for item in extracted_contents:

        if not item.content_text:
            continue

        source_blocks.append({
            "source_content_id": item.id,
            "source_asset_id": None,
            "content_type": item.content_type,
            "content_text": item.content_text,
            "page_number": item.page_number,
            "source_label": item.source_label
        })

    # Image descriptions become searchable text too
    for asset in extracted_assets:

        if not asset.visual_description:
            continue

        description = (
            "Visual description of image:\n"
            + asset.visual_description.strip()
        )

        source_label = (
            f"Image on page {asset.page_number}"
            if asset.page_number
            else f"Image {asset.id}"
        )

        source_blocks.append({
            "source_content_id": None,
            "source_asset_id": asset.id,
            "content_type": "image_description",
            "content_text": description,
            "page_number": asset.page_number,
            "source_label": source_label
        })

    if not source_blocks:
        raise HTTPException(
            status_code=422,
            detail=(
                "No extracted text or image descriptions found. "
                "Process the document first and describe its images "
                "where applicable."
            )
        )

    # 5. Generate the new chunks
    new_chunks = []

    chunk_index = 0

    for source in source_blocks:

        pieces = split_into_chunks(
            source["content_text"],
            chunk_size=1800,
            overlap=250
        )

        for piece in pieces:

            new_chunks.append(
                DocumentChunk(
                    document_id=document.id,
                    source_content_id=source["source_content_id"],
                    source_asset_id=source["source_asset_id"],
                    chunk_index=chunk_index,
                    content_type=source["content_type"],
                    chunk_text=piece,
                    page_number=source["page_number"],
                    source_label=source["source_label"],
                    char_count=len(piece)
                )
            )

            chunk_index += 1

    if not new_chunks:
        raise HTTPException(
            status_code=422,
            detail="No usable chunks were generated."
        )

    # 6. Replace previous chunks safely
    try:

        db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).delete(synchronize_session=False)

        db.add_all(new_chunks)

        db.commit()

    except Exception:

        db.rollback()

        raise

    # 7. Return a small preview
    return {
        "document_id": document.id,
        "total_chunks": len(new_chunks),
        "message": "Document chunking completed successfully.",
        "preview": [
            {
                "chunk_index": chunk.chunk_index,
                "content_type": chunk.content_type,
                "page_number": chunk.page_number,
                "source_label": chunk.source_label,
                "text_preview": chunk.chunk_text[:250]
            }
            for chunk in new_chunks[:5]
        ]
    }

@router.get("/{document_id}/chunks")
def get_document_chunks(
    document_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):

    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    chunks = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == document_id
        )
        .order_by(DocumentChunk.chunk_index)
        .all()
    )

    return {
        "document_id": document_id,
        "total_chunks": len(chunks),
        "chunks": [
            {
                "id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content_type": chunk.content_type,
                "page_number": chunk.page_number,
                "source_label": chunk.source_label,
                "char_count": chunk.char_count,
                "chunk_text": chunk.chunk_text
            }
            for chunk in chunks
        ]
    }

@router.post("/{document_id}/index")
def index_document(
    document_id: int,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    # 1. Find the document
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if document.status != "ready":
        raise HTTPException(
            status_code=409,
            detail="Document must be processed first."
        )

    # 2. Retrieve its chunks
    chunks = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == document_id
        )
        .order_by(DocumentChunk.chunk_index)
        .all()
    )

    if not chunks:
        raise HTTPException(
            status_code=422,
            detail="No chunks found. Chunk the document first."
        )

    try:

        # 3. Generate embeddings and save them
        total_indexed = index_document_chunks(
            document=document,
            chunks=chunks,
            batch_size=8
        )

        return {
            "document_id": document.id,
            "document_name": document.original_filename,
            "indexed_chunks": total_indexed,
            "embedding_model": "all-MiniLM-L6-v2",
            "vector_collection": "company_knowledge_v1",
            "message": "Document indexed successfully."
        }

    except Exception:

        import logging

        logging.exception(
            "Failed to index document %s",
            document_id
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Document indexing failed. "
                "Check the backend terminal."
            )
        )

@router.patch("/{document_id}/visibility")
def update_document_visibility(
    document_id: int,
    http_request: Request,
    visibility: str = Body(..., embed=True),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    
    if visibility not in [
        "all_employees",
        "admin_only",
    ]:

        raise HTTPException(
            status_code=400,
            detail="Invalid document visibility."
        )

    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:

        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    old_visibility = document.visibility

    if old_visibility == visibility:

        return {
            "message": "Document visibility is already set to this value.",
            "document_id": document.id,
            "visibility": visibility
        }

    try:

        # Update ChromaDB metadata first.
        # SQLite remains the final permission authority.
        collection = get_collection()

        vector_records = collection.get(
            where={
                "document_id": document.id
            },
            include=["metadatas"]
        )

        vector_ids = vector_records["ids"]

        metadata_rows = (
            vector_records["metadatas"] or []
        )

        updated_metadata = []

        for metadata in metadata_rows:

            metadata_copy = dict(metadata or {})

            metadata_copy["visibility"] = visibility

            updated_metadata.append(metadata_copy)

        if vector_ids:

            collection.update(
                ids=vector_ids,
                metadatas=updated_metadata
            )

        # Update authoritative database permissions.
        document.visibility = visibility

        # Record the change.
        record_audit_event(
            db=db,
            actor_user_id=admin.id,
            request_id=getattr(
                http_request.state,
                "request_id",
                None
            ) if http_request else None,
            action="document.visibility_changed",
            outcome="success",
            resource_type="document",
            resource_id=str(document.id),
            details={
                "previous_visibility": old_visibility,
                "new_visibility": visibility
            }
        )

        db.commit()

        return {
            "message": "Document visibility updated.",
            "document_id": document.id,
            "previous_visibility": old_visibility,
            "visibility": document.visibility,
            "vectors_updated": len(vector_ids)
        }

    except Exception:

        db.rollback()

        import logging

        logging.exception(
            "Failed to change visibility for document %s",
            document_id
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Could not update document visibility. "
                "Check the backend logs."
            )
        )

@router.patch("/{document_id}/permissions")
def update_document_permissions(
    document_id: int,

    permission_data: DocumentPermissionsUpdate,

    http_request: Request,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    # 1. Find the document.
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:

        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    visibility = permission_data.visibility

    department_ids = permission_data.department_ids
    role_ids = permission_data.role_ids

    # 2. Validate department assignments.
    if visibility in ("selected_departments", "departments_and_roles"):

        if not department_ids:

            raise HTTPException(
                status_code=400,
                detail=(
                    "Select at least one department "
                    "for department-restricted access."
                )
            )

        if len(department_ids) != len(set(department_ids)):

            raise HTTPException(
                status_code=400,
                detail="Duplicate department IDs are not allowed."
            )

        departments = (
            db.query(Department)
            .filter(
                Department.id.in_(department_ids),
                Department.is_active.is_(True)
            )
            .all()
        )

        if len(departments) != len(department_ids):

            raise HTTPException(
                status_code=400,
                detail=(
                    "One or more departments do not exist "
                    "or are inactive."
                )
            )

    elif department_ids:

        raise HTTPException(
            status_code=400,
            detail="Department IDs should only be provided for department-based visibility.",
        )

    if visibility in ("selected_roles", "departments_and_roles"):
        if not role_ids:
            raise HTTPException(status_code=400, detail="Select at least one custom role.")
        if len(role_ids) != len(set(role_ids)):
            raise HTTPException(status_code=400, detail="Duplicate role IDs are not allowed.")
        roles = db.query(CustomRole).filter(
            CustomRole.id.in_(role_ids),
            CustomRole.is_active.is_(True),
        ).all()
        if len(roles) != len(role_ids):
            raise HTTPException(status_code=400, detail="One or more roles are invalid or inactive.")
    elif role_ids:
        raise HTTPException(
            status_code=400,
            detail="Role IDs should only be provided for role-based visibility.",
        )

    # 3. Preserve previous permission information.
    previous_visibility = document.visibility

    previous_departments = [
        item.department_id
        for item in (
            db.query(DocumentDepartmentAccess)
            .filter(
                DocumentDepartmentAccess.document_id
                == document.id
            )
            .all()
        )
    ]
    previous_roles = [
        item.role_id
        for item in db.query(DocumentRoleAccess)
        .filter(DocumentRoleAccess.document_id == document.id)
        .all()
    ]

    # 4. Update the authoritative SQLite permissions.
    try:

        db.query(DocumentDepartmentAccess).filter(
            DocumentDepartmentAccess.document_id
            == document.id
        ).delete(
            synchronize_session=False
        )
        db.query(DocumentRoleAccess).filter(
            DocumentRoleAccess.document_id == document.id
        ).delete(synchronize_session=False)

        document.visibility = visibility

        if visibility in ("selected_departments", "departments_and_roles"):

            for department_id in department_ids:

                db.add(
                    DocumentDepartmentAccess(
                        document_id=document.id,
                        department_id=department_id
                    )
                )
        if visibility in ("selected_roles", "departments_and_roles"):
            for role_id in role_ids:
                db.add(DocumentRoleAccess(
                    document_id=document.id,
                    role_id=role_id,
                ))

        # 5. Record the security change.
        record_audit_event(
            db=db,
            actor_user_id=admin.id,
            request_id=getattr(
                http_request.state,
                "request_id",
                None
            ),
            action="document.permissions_changed",
            outcome="success",
            resource_type="document",
            resource_id=str(document.id),
            details={
                "previous_visibility": previous_visibility,
                "new_visibility": visibility,
                "previous_department_ids": previous_departments,
                "new_department_ids": department_ids,
                "previous_role_ids": previous_roles,
                "new_role_ids": role_ids,
            }
        )

        # Commit SQLite first.
        # It is our final authority for access control.
        db.commit()

    except Exception:

        db.rollback()

        logging.exception(
            "Document permission update failed."
        )

        raise HTTPException(
            status_code=500,
            detail="Document permissions could not be updated."
        )

    # 6. Synchronize ChromaDB metadata after the
    # authoritative database transaction succeeds.
    vector_sync_success = True

    try:

        collection = get_collection()

        records = collection.get(
            where={
                "document_id": document.id
            },
            include=["metadatas"]
        )

        vector_ids = records["ids"]

        metadata_rows = records["metadatas"] or []

        updated_metadata = []

        for metadata in metadata_rows:

            updated = dict(metadata or {})

            updated["visibility"] = visibility

            updated_metadata.append(updated)

        if vector_ids:

            collection.update(
                ids=vector_ids,
                metadatas=updated_metadata
            )

    except Exception:

        vector_sync_success = False

        logging.exception(
            "Vector metadata synchronization failed "
            "for document %s",
            document.id
        )

    return {
        "message": "Document permissions updated.",

        "document_id": document.id,

        "visibility": visibility,

        "department_ids": department_ids,
        "role_ids": role_ids,

        "vector_metadata_synchronized": vector_sync_success
    }

@router.get("/{document_id}/permissions")
def get_document_permissions(
    document_id: int,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:

        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    assignments = (
        db.query(DocumentDepartmentAccess)
        .filter(
            DocumentDepartmentAccess.document_id == document_id
        )
        .order_by(
            DocumentDepartmentAccess.department_id
        )
        .all()
    )
    role_assignments = (
        db.query(DocumentRoleAccess)
        .filter(DocumentRoleAccess.document_id == document_id)
        .order_by(DocumentRoleAccess.role_id)
        .all()
    )

    return {
        "document_id": document.id,
        "visibility": document.visibility,
        "department_ids": [
            assignment.department_id
            for assignment in assignments
        ],
        "role_ids": [
            assignment.role_id
            for assignment in role_assignments
        ],
    }