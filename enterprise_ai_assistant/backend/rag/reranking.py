import logging
import os

from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = os.getenv(
    "RERANKER_MODEL",
    "cross-encoder/ms-marco-MiniLM-L2-v2"
)

DEVICE = os.getenv(
    "RERANKER_DEVICE",
    "cpu"
)

BATCH_SIZE = int(
    os.getenv("RERANKER_BATCH_SIZE", "4")
)

def is_reranker_enabled() -> bool:
    """
    Check whether reranking is enabled.
    """

    return os.getenv(
        "RERANKER_ENABLED",
        "true"
    ).lower() in ("true", "1", "yes")

@lru_cache(maxsize=1)
def get_reranker():
    """
    Load the Cross-Encoder model once.
    """

    from sentence_transformers import CrossEncoder

    model = CrossEncoder(
        MODEL_NAME,
        device=DEVICE,
        max_length=384
    )

    return model

def rerank_results(
    query: str,
    candidates: list,
    top_k: int = 5
):
    """
    Rerank hybrid-search candidates using a Cross-Encoder.

    Returns the most relevant candidates first.
    """

    if not query or not query.strip():
        raise ValueError(
            "Reranking query cannot be empty."
        )

    if top_k < 1 or top_k > 10:
        raise ValueError(
            "top_k must be between 1 and 10."
        )

    if not candidates:
        return []

    # Keep a bounded number of candidates.
    # Cross-Encoders score every query-document pair,
    # so sending hundreds would increase latency.
    candidates = candidates[:30]

    # When disabled, retain hybrid-search ordering.
    if not is_reranker_enabled():

        ranked = sorted(
            candidates,
            key=lambda item: item.get(
                "rrf_score",
                0.0
            ),
            reverse=True
        )

        return ranked[:top_k]

    try:

        model = get_reranker()

        # Create question-and-document pairs.
        pairs = [
            (
                query,
                candidate["content"]
            )
            for candidate in candidates
        ]

        # Score each pair.
        scores = model.predict(
            pairs,
            batch_size=BATCH_SIZE,
            show_progress_bar=False,
            convert_to_numpy=True
        )

        # Attach scores to copies of the candidates.
        ranked_results = []

        for candidate, score in zip(
            candidates,
            scores
        ):

            result = candidate.copy()

            result["rerank_score"] = float(score)

            ranked_results.append(result)

        # Highest Cross-Encoder scores come first.
        ranked_results.sort(
            key=lambda item: item["rerank_score"],
            reverse=True
        )

        # Record final ranking positions.
        for rank, result in enumerate(
            ranked_results,
            start=1
        ):

            result["rerank_rank"] = rank

        return ranked_results[:top_k]

    except Exception:

        # Retrieval must remain operational even if
        # the reranking model is unavailable.
        logging.exception(
            "Reranking failed. "
            "Falling back to hybrid-search ranking."
        )

        ranked = sorted(
            candidates,
            key=lambda item: item.get(
                "rrf_score",
                0.0
            ),
            reverse=True
        )

        return ranked[:top_k]