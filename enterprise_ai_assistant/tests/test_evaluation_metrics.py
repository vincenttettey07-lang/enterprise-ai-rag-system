
from backend.rag.evaluation import (
    precision_at_k,
    recall_at_k,
    reciprocal_rank_at_k,
    ndcg_at_k
)


def test_retrieval_metrics():

    test_case = {
        "expected_sources": [
            {
                "document_name": "Employee_Handbook.pdf",
                "page_number": 12
            },
            {
                "document_name": "Leave_Policy.pdf",
                "page_number": 4
            }
        ]
    }

    results = [
        {
            "chunk_id": 1,
            "document_name": "General_Guide.pdf",
            "page_number": 3
        },
        {
            "chunk_id": 2,
            "document_name": "Employee_Handbook.pdf",
            "page_number": 12
        },
        {
            "chunk_id": 3,
            "document_name": "Leave_Policy.pdf",
            "page_number": 4
        }
    ]

    assert precision_at_k(
        results,
        test_case,
        k=3
    ) == 2 / 3

    assert recall_at_k(
        results,
        test_case,
        k=3
    ) == 1.0

    assert reciprocal_rank_at_k(
        results,
        test_case,
        k=3
    ) == 0.5

    assert 0 < ndcg_at_k(
        results,
        test_case,
        k=3
    ) < 1


def test_no_relevant_results():

    test_case = {
        "expected_document_names": [
            "Employee_Handbook.pdf"
        ]
    }

    results = [
        {
            "chunk_id": 5,
            "document_name": "Company_News.pdf",
            "page_number": 2
        }
    ]

    assert recall_at_k(
        results,
        test_case,
        k=5
    ) == 0.0

    assert reciprocal_rank_at_k(
        results,
        test_case,
        k=5
    ) == 0.0


def test_chunk_id_evaluation():

    test_case = {
        "expected_chunk_ids": [15, 17]
    }

    results = [
        {
            "chunk_id": 15
        },
        {
            "chunk_id": 20
        },
        {
            "chunk_id": 17
        }
    ]

    assert recall_at_k(
        results,
        test_case,
        k=3
    ) == 1.0
