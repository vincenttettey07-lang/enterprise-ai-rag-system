import os
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq").strip().lower()
GROQ_BASE_URL = os.getenv(
    "GROQ_BASE_URL",
    "https://api.groq.com/openai/v1",
).rstrip("/")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "60"))
GROQ_CHAT_MODEL = os.getenv("GROQ_CHAT_MODEL", "llama-3.3-70b-versatile")
GROQ_VISION_MODEL = os.getenv(
    "GROQ_VISION_MODEL",
    "meta-llama/llama-4-scout-17b-16e-instruct",
)
GROQ_QUERY_REWRITE_MODEL = os.getenv(
    "GROQ_QUERY_REWRITE_MODEL",
    GROQ_CHAT_MODEL,
)
GROQ_EVAL_MODEL = os.getenv("GROQ_EVAL_MODEL", GROQ_CHAT_MODEL)


def _groq_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    formatted_messages = []
    for message in messages:
        content = message.get("content", "")
        images = message.get("images", [])
        if images:
            if not isinstance(content, str) or not isinstance(images, list):
                raise ValueError("Image messages must contain text and a list of images.")

            content_items: list[dict[str, Any]] = [
                {"type": "text", "text": content}
            ]
            for image in images:
                if not isinstance(image, str):
                    raise ValueError("Image data must be provided as a string.")
                image_url = (
                    image
                    if image.startswith("data:")
                    else f"data:image/jpeg;base64,{image}"
                )
                content_items.append({
                    "type": "image_url",
                    "image_url": {"url": image_url},
                })
            content = content_items

        formatted_messages.append({
            "role": message["role"],
            "content": content,
        })
    return formatted_messages


def _error_detail(payload: Any) -> str:
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str):
                return message
        elif isinstance(error, str):
            return error
    return "Groq request failed."


def complete_chat(
    model: str,
    messages: list[dict[str, Any]],
    max_tokens: int,
    request_id: str | None = None,
    output_format: dict[str, Any] | str | None = None,
) -> dict[str, Any]:
    """Run a non-streaming chat completion against the Groq API."""

    if LLM_PROVIDER != "groq":
        raise RuntimeError(
            f"Unsupported LLM_PROVIDER {LLM_PROVIDER!r}; this app is configured for Groq."
        )
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is missing from .env.")
    if not model.strip():
        raise ValueError("A Groq model name is required.")
    if max_tokens < 1:
        raise ValueError("max_tokens must be positive.")

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    if request_id:
        headers["X-Request-ID"] = request_id

    request_body: dict[str, Any] = {
        "model": model,
        "messages": _groq_messages(messages),
        "max_tokens": max_tokens,
        "stream": False,
    }
    if output_format is not None:
        request_body["response_format"] = (
            {"type": "json_object"}
            if isinstance(output_format, dict)
            else output_format
        )

    try:
        response = requests.post(
            f"{GROQ_BASE_URL}/chat/completions",
            json=request_body,
            headers=headers,
            timeout=(5, GROQ_TIMEOUT_SECONDS),
        )
    except requests.ConnectionError as exc:
        raise RuntimeError("Cannot connect to the Groq API.") from exc
    except requests.Timeout as exc:
        raise RuntimeError(
            f"Groq did not respond within {GROQ_TIMEOUT_SECONDS:g} seconds."
        ) from exc
    except requests.RequestException as exc:
        raise RuntimeError("The Groq API request failed.") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"Groq returned a non-JSON response (HTTP {response.status_code})."
        ) from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Groq returned an invalid chat response.")
    if not response.ok:
        detail = _error_detail(payload)
        raise RuntimeError(
            f"Groq API error ({response.status_code}): {detail}"
        )

    choices = payload.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else None
    message = choice.get("message") if isinstance(choice, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise RuntimeError("Groq response did not contain message content.")

    usage = payload.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    input_tokens = usage.get("prompt_tokens", 0) or 0
    output_tokens = usage.get("completion_tokens", 0) or 0
    return {
        "text": content,
        "model": payload.get("model", model),
        "provider": "groq",
        "provider_request_id": response.headers.get("x-request-id"),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": usage.get(
            "total_tokens",
            input_tokens + output_tokens,
        ) or 0,
    }


def check_groq() -> dict[str, Any]:
    """Check that the Groq API is reachable and configured models are available."""

    if LLM_PROVIDER != "groq":
        raise RuntimeError(
            f"Unsupported LLM_PROVIDER {LLM_PROVIDER!r}; this app is configured for Groq."
        )
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is missing from .env.")

    try:
        response = requests.get(
            f"{GROQ_BASE_URL}/models",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            timeout=(3, GROQ_TIMEOUT_SECONDS),
        )
    except requests.RequestException as exc:
        raise RuntimeError("Cannot connect to the Groq API.") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Groq returned an invalid model-list response.") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("Groq returned an invalid model-list response.")
    if not response.ok:
        raise RuntimeError(
            f"Groq API error ({response.status_code}): {_error_detail(payload)}"
        )

    model_data = payload.get("data")
    if not isinstance(model_data, list):
        raise RuntimeError("Groq returned an invalid model-list response.")
    available_models = {
        model.get("id")
        for model in model_data
        if isinstance(model, dict) and model.get("id")
    }
    configured_models = {
        GROQ_CHAT_MODEL,
        GROQ_QUERY_REWRITE_MODEL,
        GROQ_EVAL_MODEL,
    }
    if os.getenv("VISION_ENABLED", "true").lower() in ("true", "1", "yes"):
        configured_models.add(GROQ_VISION_MODEL)

    missing_models = sorted(configured_models - available_models)
    return {
        "status": "missing_models" if missing_models else "healthy",
        "available_models": sorted(available_models),
        "missing_models": missing_models,
    }
