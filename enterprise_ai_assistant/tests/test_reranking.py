from backend.rag.reranking import rerank_results

class FakeReranker:
    """
    A fake model for testing without downloading
    the real Cross-Encoder.
    """

    def predict(self, pairs, **kwargs):
        return [2.0, 0.1, 0.8]

def sample_candidates():

    return [
        {
            "chunk_id": 1,
            "content": "Information about annual leave.",
            "rrf_score": 0.02
        },
        {
            "chunk_id": 2,
            "content": "Information about employee salaries.",
            "rrf_score": 0.04
        },
        {
            "chunk_id": 3,
            "content": "Information about leave approval.",
            "rrf_score": 0.03
        }
    ]

def test_reranking_changes_result_order(monkeypatch):

    monkeypatch.setenv(
        "RERANKER_ENABLED",
        "true"
    )

    fake_model = FakeReranker()

    monkeypatch.setattr(
        "backend.rag.reranking.get_reranker",
        lambda: fake_model
    )

    results = rerank_results(
        query="How does annual leave work?",
        candidates=sample_candidates(),
        top_k=2
    )

    assert results[0]["chunk_id"] == 1
    assert results[1]["chunk_id"] == 3

    assert results[0]["rerank_score"] == 2.0
    assert results[0]["rerank_rank"] == 1

def test_reranking_can_be_disabled(monkeypatch):

    monkeypatch.setenv(
        "RERANKER_ENABLED",
        "false"
    )

    results = rerank_results(
        query="How does annual leave work?",
        candidates=sample_candidates(),
        top_k=2
    )

    # Falls back to RRF ordering.
    assert results[0]["chunk_id"] == 2
    assert results[1]["chunk_id"] == 3

def test_empty_candidates_return_empty_results():

    results = rerank_results(
        query="What is the leave policy?",
        candidates=[],
        top_k=5
    )

    assert results == []