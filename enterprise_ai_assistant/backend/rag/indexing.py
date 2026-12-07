import uuid

from ..models import Document, DocumentChunk

from .embeddings import embed_texts
from .vector_store import get_collection

def index_document_chunks(
    document: Document,
    chunks: list[DocumentChunk],
    batch_size: int = 8
):
    """
    Safely index document chunks in ChromaDB.

    New vectors are staged under a unique generation ID.
    Previous vectors are removed only after the new
    generation has been successfully stored.
    """

    if not chunks:
        raise ValueError(
            "There are no chunks to index."
        )

    if batch_size < 1:
        raise ValueError(
            "Batch size must be positive."
        )

    collection = get_collection()

    # Every indexing attempt gets a unique generation.
    generation_id = uuid.uuid4().hex

    staged_vector_ids = []

    try:

        # Process chunks in small batches.
        for start in range(
            0,
            len(chunks),
            batch_size
        ):

            batch = chunks[
                start:start + batch_size
            ]

            texts = [
                chunk.chunk_text
                for chunk in batch
            ]

            # Generate embeddings.
            embeddings = embed_texts(
                texts,
                batch_size=batch_size
            )

            vector_ids = [
                (
                    f"doc_{document.id}_"
                    f"gen_{generation_id}_"
                    f"chunk_{chunk.id}"
                )
                for chunk in batch
            ]

            metadata = []

            for chunk in batch:

                metadata.append({

                    "document_id": document.id,

                    "chunk_id": chunk.id,

                    "chunk_index": chunk.chunk_index,

                    "visibility": document.visibility,

                    "content_type": chunk.content_type,

                    "page_number": (
                        chunk.page_number
                        if chunk.page_number is not None
                        else -1
                    ),

                    "source_label": (
                        chunk.source_label
                        or "Unknown source"
                    ),

                    "document_name": (
                        document.original_filename
                    ),

                    # Identifies this indexing version.
                    "index_generation": generation_id

                })

            # Add the new version without deleting
            # existing working vectors.
            collection.upsert(
                ids=vector_ids,
                embeddings=embeddings.tolist(),
                documents=texts,
                metadatas=metadata
            )

            staged_vector_ids.extend(
                vector_ids
            )

        # Verify that every staged vector exists.
        saved_records = collection.get(
            ids=staged_vector_ids,
            include=["metadatas"]
        )

        if len(saved_records["ids"]) != len(chunks):
            raise RuntimeError(
                "Not all new vectors were saved successfully."
            )

        # Get existing vectors belonging to this document.
        existing_records = collection.get(
            where={
                "document_id": document.id
            },
            include=["metadatas"]
        )

        # Find old generations that can now be removed.
        old_vector_ids = []

        for vector_id, metadata in zip(
            existing_records["ids"],
            existing_records["metadatas"]
        ):

            if (
                not metadata
                or metadata.get("index_generation")
                != generation_id
            ):

                old_vector_ids.append(
                    vector_id
                )

        # Remove old generations only after
        # the new generation has been verified.
        if old_vector_ids:

            collection.delete(
                ids=old_vector_ids
            )

        return len(chunks)

    except Exception:

        # Remove only the vectors created by
        # this failed attempt.
        if staged_vector_ids:

            try:

                collection.delete(
                    ids=staged_vector_ids
                )

            except Exception:

                import logging

                logging.exception(
                    "Could not clean up staged vectors "
                    "for document %s",
                    document.id
                )

        raise