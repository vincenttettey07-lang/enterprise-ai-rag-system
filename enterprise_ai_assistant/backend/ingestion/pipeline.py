import os
import logging

from pathlib import Path

from sqlalchemy.orm import Session

from ..models import (
    Document,
    DocumentContent,
    DocumentAsset,
    DocumentChunk
)

from .extractors import extract_document
from .chunking import split_into_chunks

from ..rag.indexing import index_document_chunks
from ..rag.vector_store import delete_document_vectors

logger = logging.getLogger("enterprise.ingestion")

PROJECT_ROOT = Path(__file__).resolve().parents[2]

UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"

EXTRACTED_IMAGE_DIR = (
    PROJECT_ROOT / "data" / "extracted_images"
)

def is_vision_enabled():

    return os.getenv(
        "VISION_ENABLED",
        "true"
    ).lower() in ("true", "1", "yes")

def process_document_pipeline(
    document_id: int,
    db: Session,
    report_progress
):
    """
    Full document ingestion workflow:

    1. Extract text and images.
    2. Run OCR during extraction.
    3. Describe images using vision.
    4. Generate chunks.
    5. Create embeddings.
    6. Index chunks in ChromaDB.
    7. Mark the document as ready.
    """

    document = db.get(
        Document,
        document_id
    )

    if document is None:
        raise ValueError(
            "Document does not exist."
        )

    if document.is_deleted:
        raise ValueError(
            "Deleted documents cannot be processed."
        )

    # Handle a worker crash after successful ingestion
    # but before the job status was updated.
    if document.status == "ready":
        return {
            "document_id": document.id,
            "message": "Document was already processed.",
            "already_processed": True
        }

    if document.status not in [
        "uploaded",
        "failed",
        "processing"
    ]:
        raise ValueError(
            "Document cannot be processed in its current state."
        )

    file_path = (
        UPLOAD_DIR / document.stored_filename
    ).resolve()

    if not file_path.is_relative_to(UPLOAD_DIR.resolve()):
        raise ValueError(
            "Invalid document storage path."
        )

    if not file_path.is_file():
        raise FileNotFoundError(
            "Original document file is missing."
        )

    # The document becomes processing before
    # long-running work starts.
    document.status = "processing"

    db.commit()

    newly_created_images = []

    indexing_completed = False
    database_records_committed = False

    try:

        # ------------------------------------------
        # STAGE 1: DOCUMENT EXTRACTION
        # ------------------------------------------

        report_progress(
            5,
            "extracting_document"
        )

        contents, assets = extract_document(
            file_path,
            document.id
        )

        for asset in assets:

            stored_name = asset["stored_filename"]

            newly_created_images.append(
                stored_name
            )

        report_progress(
            20,
            "extraction_completed"
        )

        # Remove previous extracted database records.
        # The document is not ready, so these records
        # are not currently being served to employees.
        db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document.id
        ).delete(synchronize_session=False)

        db.query(DocumentContent).filter(
            DocumentContent.document_id == document.id
        ).delete(synchronize_session=False)

        db.query(DocumentAsset).filter(
            DocumentAsset.document_id == document.id
        ).delete(synchronize_session=False)

        # Save extracted text.
        content_records = []

        for item in contents:

            record = DocumentContent(
                document_id=document.id,
                content_type=item["content_type"],
                content_text=item["content_text"],
                page_number=item["page_number"],
                source_label=item["source_label"]
            )

            db.add(record)

            content_records.append(record)

        # Save image records.
        asset_records = []

        for item in assets:

            record = DocumentAsset(
                document_id=document.id,
                stored_filename=item["stored_filename"],
                mime_type=item["mime_type"],
                page_number=item["page_number"],
                ocr_text=item["ocr_text"]
            )

            db.add(record)

            asset_records.append(record)

        # Generate database IDs for source references.
        db.flush()

        # ------------------------------------------
        # STAGE 2: IMAGE UNDERSTANDING
        # ------------------------------------------

        if is_vision_enabled() and asset_records:

            from .vision import describe_image

            total_images = len(asset_records)

            for index, asset in enumerate(
                asset_records,
                start=1
            ):

                image_path = (
                    EXTRACTED_IMAGE_DIR
                    / asset.stored_filename
                ).resolve()

                if not image_path.is_relative_to(
                    EXTRACTED_IMAGE_DIR.resolve()
                ):
                    raise ValueError(
                        "Invalid extracted image path."
                    )

                if not image_path.is_file():
                    raise FileNotFoundError(
                        "Extracted image is missing."
                    )

                try:
                    asset.visual_description = describe_image(image_path)
                except RuntimeError as exc:
                    logger.warning(
                        "Image understanding failed for document %s, asset %s; "
                        "continuing with extracted text: %s",
                        document.id,
                        asset.id,
                        exc,
                    )

                # Move from 25% to 60% during vision.
                progress = (
                    25
                    + int(
                        (index / total_images) * 35
                    )
                )

                progress_updated = report_progress(
                    progress,
                    "understanding_images"
                )
                if progress_updated is True:
                    database_records_committed = True

                db.flush()

        else:

            progress_updated = report_progress(
                60,
                "image_understanding_skipped"
            )
            if progress_updated is True:
                database_records_committed = True

        # ------------------------------------------
        # STAGE 3: CHUNKING
        # ------------------------------------------

        source_blocks = []

        for item in content_records:

            source_blocks.append({
                "source_content_id": item.id,
                "source_asset_id": None,
                "content_type": item.content_type,
                "content_text": item.content_text,
                "page_number": item.page_number,
                "source_label": item.source_label
            })

        for asset in asset_records:

            if not asset.visual_description:
                continue

            description = (
                "Visual description of image:\n"
                + asset.visual_description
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
            raise ValueError(
                "No searchable document content could be extracted."
            )

        db.add_all(new_chunks)

        db.flush()

        report_progress(
            70,
            "chunking_completed"
        )

        # ------------------------------------------
        # STAGE 4: EMBEDDING AND VECTOR INDEXING
        # ------------------------------------------

        report_progress(
            75,
            "generating_embeddings"
        )

        total_indexed = index_document_chunks(
            document=document,
            chunks=new_chunks,
            batch_size=8
        )

        indexing_completed = True

        report_progress(
            95,
            "indexing_completed"
        )

        # ------------------------------------------
        # STAGE 5: MARK DOCUMENT READY
        # ------------------------------------------

        db.refresh(document, attribute_names=["is_deleted"])
        if document.is_deleted:
            raise ValueError(
                "Document was deleted while it was being processed."
            )

        document.status = "ready"

        if not document.is_current:
            (
                db.query(Document)
                .filter(
                    Document.document_group_id == document.document_group_id,
                    Document.id != document.id,
                    Document.is_current.is_(True),
                    Document.is_deleted.is_(False),
                )
                .update(
                    {Document.is_current: False},
                    synchronize_session=False,
                )
            )
            document.is_current = True

        db.commit()

        report_progress(
            100,
            "completed"
        )

        return {
            "document_id": document.id,
            "text_segments": len(contents),
            "images_extracted": len(assets),
            "chunks_created": len(new_chunks),
            "vectors_indexed": total_indexed,
            "status": "ready"
        }

    except Exception:

        db.rollback()

        if database_records_committed:
            try:
                for model in (
                    DocumentChunk,
                    DocumentContent,
                    DocumentAsset,
                ):
                    (
                        db.query(model)
                        .filter(model.document_id == document.id)
                        .delete(synchronize_session=False)
                    )
                db.commit()
            except Exception:
                db.rollback()
                logger.exception(
                    "Failed to remove incomplete document records for %s",
                    document.id,
                )

        # The pipeline is not complete, so remove
        # any vectors created by this failed attempt.
        if indexing_completed:

            try:
                delete_document_vectors(
                    document.id
                )

            except Exception:

                logger.exception(
                    "Failed to remove incomplete vector index."
                )

        # Remove only image files generated by this attempt.
        for stored_name in newly_created_images:

            image_path = (
                EXTRACTED_IMAGE_DIR
                / stored_name
            ).resolve()

            if image_path.is_relative_to(
                EXTRACTED_IMAGE_DIR.resolve()
            ) and image_path.is_file():

                image_path.unlink()

        logger.exception(
            "Document ingestion failed for document %s",
            document.id
        )

        raise
