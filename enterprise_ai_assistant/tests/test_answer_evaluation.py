
from backend.rag.answer_evaluation import (
    get_citation_integrity,
    match_expected_sources,
    evaluate_answer_quality
)

from backend.rag.answer import NO_EVIDENCE_ANSWER


def test_valid_citation():

    answer = (
        "Employees receive 21 working days of annual leave. [S1]"
    )

    sources = [
        {
            "source_id": "S1",
            "document_name": "Employee_Handbook.pdf",
            "page_number": 12
        }
    ]

    result = get_citation_integrity(
        answer,
        sources
    )

    assert result["citation_integrity"] is True
    assert result["citation_coverage"] is True
    assert result["invalid_citations"] == []


def test_invalid_citation():

    answer = (
        "Employees receive 21 working days of annual leave. [S5]"
    )

    sources = [
        {
            "source_id": "S1",
            "document_name": "Employee_Handbook.pdf",
            "page_number": 12
        }
    ]

    result = get_citation_integrity(
        answer,
        sources
    )

    assert result["citation_integrity"] is False
    assert result["invalid_citations"] == ["S5"]


def test_expected_source_matching():

    actual_sources = [
        {
            "document_name": "Employee_Handbook.pdf",
            "page_number": 12
        }
    ]

    expected_sources = [
        {
            "document_name": "Employee_Handbook.pdf",
            "page_number": 12
        }
    ]

    result = match_expected_sources(
        actual_sources,
        expected_sources
    )

    assert result["expected_source_precision"] == 1.0
    assert result["expected_source_recall"] == 1.0


def test_correct_abstention():

    test_case = {
        "expected_sources": [],
        "should_abstain": True
    }

    result = evaluate_answer_quality(
        question="Does the company provide free houses?",
        answer=NO_EVIDENCE_ANSWER,
        sources=[],
        retrieved_results=[],
        test_case=test_case,
        use_llm_judge=False
    )

    assert result["abstained"] is True
    assert result["abstention_correct"] is True
    assert result["citation_coverage"] is True


def test_incorrect_abstention():

    test_case = {
        "expected_sources": [],
        "should_abstain": True
    }

    answer = (
        "Yes, all employees receive free houses."
    )

    result = evaluate_answer_quality(
        question="Does the company provide free houses?",
        answer=answer,
        sources=[],
        retrieved_results=[],
        test_case=test_case,
        use_llm_judge=False
    )

    assert result["abstained"] is False
    assert result["abstention_correct"] is False
    assert result["citation_coverage"] is False
