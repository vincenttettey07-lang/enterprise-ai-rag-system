
import math


def get_matching_sources(
    result: dict,
    test_case: dict
) -> set:
    """
    Determine which expected sources a result matches.

    Prefer document names and page numbers because
    database chunk IDs can change after reprocessing.
    """

    expected_chunk_ids = set(
        test_case.get("expected_chunk_ids", [])
    )

    expected_sources = test_case.get(
        "expected_sources", []
    )

    expected_document_names = set(
        test_case.get("expected_document_names", [])
    )

    matches = set()

    # Option 1: Match exact chunk IDs.
    if expected_chunk_ids:

        if result["chunk_id"] in expected_chunk_ids:
            matches.add(
                f"chunk:{result['chunk_id']}"
            )

    # Option 2: Match document name and optional page.
    elif expected_sources:

        for source in expected_sources:

            expected_name = source["document_name"]

            expected_page = source.get("page_number")

            name_matches = (
                result["document_name"] == expected_name
            )

            page_matches = (
                expected_page is None
                or result["page_number"] == expected_page
            )

            if name_matches and page_matches:

                key = (
                    f"{expected_name}:"
                    f"{expected_page}"
                )

                matches.add(key)

    # Option 3: Match document names alone.
    elif expected_document_names:

        if result["document_name"] in expected_document_names:

            matches.add(
                result["document_name"]
            )

    return matches


def precision_at_k(
    results: list,
    test_case: dict,
    k: int = 5
) -> float:
    """
    Calculate Precision@K.

    Relevant results divided by K.
    """

    top_results = results[:k]

    relevant_count = sum(
        1
        for result in top_results
        if get_matching_sources(result, test_case)
    )

    return relevant_count / k


def recall_at_k(
    results: list,
    test_case: dict,
    k: int = 5
) -> float:
    """
    Calculate Recall@K.

    Expected sources found divided by
    total expected sources.
    """

    expected_count = (
        len(test_case.get("expected_chunk_ids", []))
        or len(test_case.get("expected_sources", []))
        or len(test_case.get("expected_document_names", []))
    )

    if expected_count == 0:
        return 0.0

    found_sources = set()

    for result in results[:k]:

        found_sources.update(
            get_matching_sources(result, test_case)
        )

    return min(
        len(found_sources) / expected_count,
        1.0
    )


def reciprocal_rank_at_k(
    results: list,
    test_case: dict,
    k: int = 5
) -> float:
    """
    Calculate Reciprocal Rank at K.

    If the first relevant result is in position 2,
    the score is 1/2.
    """

    for rank, result in enumerate(
        results[:k],
        start=1
    ):

        if get_matching_sources(result, test_case):

            return 1 / rank

    return 0.0


def ndcg_at_k(
    results: list,
    test_case: dict,
    k: int = 5
) -> float:
    """
    Calculate normalized Discounted Cumulative Gain
    using binary relevance.
    """

    relevance = [
        1 if get_matching_sources(result, test_case) else 0
        for result in results[:k]
    ]

    dcg = sum(
        score / math.log2(rank + 1)
        for rank, score in enumerate(
            relevance,
            start=1
        )
    )

    expected_count = (
        len(test_case.get("expected_chunk_ids", []))
        or len(test_case.get("expected_sources", []))
        or len(test_case.get("expected_document_names", []))
    )

    ideal_relevant_count = min(
        expected_count,
        k
    )

    if ideal_relevant_count == 0:
        return 0.0

    ideal_relevance = [
        1
    ] * ideal_relevant_count

    ideal_dcg = sum(
        score / math.log2(rank + 1)
        for rank, score in enumerate(
            ideal_relevance,
            start=1
        )
    )

    return dcg / ideal_dcg if ideal_dcg else 0.0


def evaluate_retrieval(
    results: list,
    test_case: dict,
    k: int = 5
) -> dict:
    """
    Calculate all retrieval metrics for one question.
    """

    return {
        "precision_at_k": precision_at_k(
            results,
            test_case,
            k
        ),

        "recall_at_k": recall_at_k(
            results,
            test_case,
            k
        ),

        "mrr_at_k": reciprocal_rank_at_k(
            results,
            test_case,
            k
        ),

        "ndcg_at_k": ndcg_at_k(
            results,
            test_case,
            k
        ),

        "retrieved_count": len(results[:k])
    }
