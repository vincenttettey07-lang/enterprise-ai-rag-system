import os

from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = os.getenv(
    "EMBEDDING_MODEL",
    "sentence-transformers/all-MiniLM-L6-v2"
)

DEVICE = os.getenv(
    "EMBEDDING_DEVICE",
    "cpu"
)

@lru_cache(maxsize=1)
def get_embedding_model():
    """
    Load the embedding model once and reuse it.
    """

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(
        MODEL_NAME,
        device=DEVICE
    )

    return model

def embed_texts(
    texts: list[str],
    batch_size: int = 8
):
    """
    Convert multiple text chunks into embeddings.
    """

    if not texts:
        return []

    model = get_embedding_model()

    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    return embeddings

def embed_query(query: str):
    """
    Convert an employee's question into an embedding.
    """

    if not query or not query.strip():
        raise ValueError(
            "Search query cannot be empty."
        )

    model = get_embedding_model()

    embedding = model.encode(
        [query.strip()],
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    return embedding[0].tolist()