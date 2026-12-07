from functools import lru_cache
from pathlib import Path

import chromadb

PROJECT_ROOT = Path(__file__).resolve().parents[2]

VECTOR_STORE_DIR = (
    PROJECT_ROOT / "data" / "vector_store"
)

COLLECTION_NAME = "company_knowledge_v1"

@lru_cache(maxsize=1)
def get_chroma_client():
    """
    Create a persistent local ChromaDB client.
    """

    VECTOR_STORE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    client = chromadb.PersistentClient(
        path=str(VECTOR_STORE_DIR)
    )

    return client

@lru_cache(maxsize=1)
def get_collection():
    """
    Get or create the company's knowledge collection.
    """

    client = get_chroma_client()

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,

        metadata={
            "hnsw:space": "cosine"
        }
    )

    return collection

def delete_document_vectors(document_id: int):
    """
    Remove all vector records belonging
    to a particular document.
    """

    collection = get_collection()

    collection.delete(
        where={
            "document_id": document_id
        }
    )