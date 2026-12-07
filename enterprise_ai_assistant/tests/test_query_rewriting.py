
from backend.rag.query_rewriting import (
    needs_query_rewriting
)


def test_ambiguous_follow_up_needs_rewriting():

    history = [
        {
            "role": "user",
            "content": "How many annual leave days do employees receive?"
        },
        {
            "role": "assistant",
            "content": "Employees receive 21 working days."
        }
    ]

    question = "What happens if I don't use all of them?"

    assert needs_query_rewriting(
        question,
        history
    ) is True


def test_standalone_question_does_not_need_rewriting():

    history = [
        {
            "role": "user",
            "content": "Tell me about annual leave."
        }
    ]

    question = "What are the company's working hours?"

    assert needs_query_rewriting(
        question,
        history
    ) is False


def test_first_question_does_not_need_rewriting():

    question = "What about annual leave?"

    assert needs_query_rewriting(
        question,
        []
    ) is False
