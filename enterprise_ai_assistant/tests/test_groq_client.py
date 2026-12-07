import pytest
import requests

from backend import ai_client
from backend import main


class FakeResponse:
    def __init__(self, status_code, payload, headers=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self.payload = payload
        self.headers = headers or {}

    def json(self):
        return self.payload

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(response=self)


def test_complete_chat_uses_groq_and_maps_usage(monkeypatch):
    seen = {}

    def fake_post(url, **kwargs):
        seen["url"] = url
        seen.update(kwargs)
        return FakeResponse(
            200,
            {
                "id": "chatcmpl-123",
                "model": "llama-3.3-70b-versatile",
                "choices": [{"message": {"content": "Groq answer"}}],
                "usage": {
                    "prompt_tokens": 20,
                    "completion_tokens": 5,
                    "total_tokens": 25,
                },
            },
            {"x-request-id": "provider-123"},
        )

    monkeypatch.setattr(ai_client.requests, "post", fake_post)
    monkeypatch.setattr(ai_client, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(ai_client, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(ai_client, "GROQ_BASE_URL", "https://api.groq.test/v1")

    result = ai_client.complete_chat(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": "Hello"}],
        max_tokens=64,
        request_id="request-123",
        output_format={"type": "object"},
    )

    assert seen["url"] == "https://api.groq.test/v1/chat/completions"
    assert seen["json"]["stream"] is False
    assert seen["json"]["model"] == "llama-3.3-70b-versatile"
    assert seen["json"]["max_tokens"] == 64
    assert seen["json"]["response_format"] == {"type": "json_object"}
    assert seen["json"]["messages"] == [{"role": "user", "content": "Hello"}]
    assert seen["headers"] == {
        "Authorization": "Bearer test-key",
        "Content-Type": "application/json",
        "X-Request-ID": "request-123",
    }
    assert result == {
        "text": "Groq answer",
        "model": "llama-3.3-70b-versatile",
        "provider": "groq",
        "provider_request_id": "provider-123",
        "input_tokens": 20,
        "output_tokens": 5,
        "total_tokens": 25,
    }


def test_complete_chat_converts_image_messages_to_groq_format(monkeypatch):
    seen = {}

    def fake_post(_url, **kwargs):
        seen.update(kwargs)
        return FakeResponse(
            200,
            {"choices": [{"message": {"content": "Image description"}}]},
        )

    monkeypatch.setattr(ai_client.requests, "post", fake_post)
    monkeypatch.setattr(ai_client, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(ai_client, "GROQ_API_KEY", "test-key")

    ai_client.complete_chat(
        model="vision-model",
        messages=[
            {
                "role": "user",
                "content": "Describe this",
                "images": ["data:image/png;base64,abc123"],
            }
        ],
        max_tokens=64,
    )

    assert seen["json"]["messages"] == [{
        "role": "user",
        "content": [
            {"type": "text", "text": "Describe this"},
            {
                "type": "image_url",
                "image_url": {"url": "data:image/png;base64,abc123"},
            },
        ],
    }]


def test_complete_chat_reports_groq_api_errors(monkeypatch):
    monkeypatch.setattr(
        ai_client.requests,
        "post",
        lambda *_args, **_kwargs: FakeResponse(
            400,
            {"error": {"message": "model is unavailable"}},
        ),
    )
    monkeypatch.setattr(ai_client, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(ai_client, "GROQ_API_KEY", "test-key")

    with pytest.raises(RuntimeError, match="model is unavailable"):
        ai_client.complete_chat(
            model="missing-model",
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=20,
        )


def test_complete_chat_reports_missing_api_key(monkeypatch):
    monkeypatch.setattr(ai_client, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(ai_client, "GROQ_API_KEY", "")

    with pytest.raises(RuntimeError, match="GROQ_API_KEY is missing"):
        ai_client.complete_chat(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=20,
        )


def test_check_groq_reports_unavailable_configured_models(monkeypatch):
    class ModelsResponse:
        ok = True

        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"id": "chat-model"}]}

    monkeypatch.setattr(ai_client.requests, "get", lambda *_args, **_kwargs: ModelsResponse())
    monkeypatch.setattr(ai_client, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(ai_client, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(ai_client, "GROQ_CHAT_MODEL", "chat-model")
    monkeypatch.setattr(ai_client, "GROQ_QUERY_REWRITE_MODEL", "rewrite-model")
    monkeypatch.setattr(ai_client, "GROQ_EVAL_MODEL", "eval-model")
    monkeypatch.setattr(ai_client, "GROQ_VISION_MODEL", "vision-model")
    monkeypatch.setenv("VISION_ENABLED", "true")

    status = ai_client.check_groq()

    assert status["status"] == "missing_models"
    assert status["missing_models"] == ["eval-model", "rewrite-model", "vision-model"]


def test_readiness_requires_groq_models(monkeypatch):
    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, *_args):
            return None

    class VectorClient:
        def heartbeat(self):
            return None

    class Collection:
        def count(self):
            return 0

    monkeypatch.setattr(main.engine, "connect", lambda: Connection())
    monkeypatch.setattr(main, "get_chroma_client", lambda: VectorClient())
    monkeypatch.setattr(main, "get_collection", lambda: Collection())
    monkeypatch.setattr(main, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(
        main,
        "check_groq",
        lambda: {
            "status": "missing_models",
            "available_models": [],
            "missing_models": ["chat-model"],
        },
    )

    response = main.readiness_check()
    assert response.status_code == 503
    assert '"missing_models"' in response.body.decode()
