from sqlalchemy.orm import Session

from .models import AuditEvent, ModelUsage

def record_audit_event(
    db: Session,
    actor_user_id: int | None,
    request_id: str | None,
    action: str,
    outcome: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    details: dict | None = None
):
    """
    Add an audit event to the current database transaction.

    Do not put passwords, tokens, document contents,
    employee questions or AI responses in details.
    """

    event = AuditEvent(
        actor_user_id=actor_user_id,
        request_id=request_id,
        action=action,
        outcome=outcome,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {}
    )

    db.add(event)

    return event

def record_model_usage(
    db: Session,
    user_id: int | None,
    request_id: str | None,
    usage: dict
):
    """
    Add model usage information to the current
    database transaction.
    """

    record = ModelUsage(
        user_id=user_id,
        request_id=request_id,
        provider=usage.get("provider", "groq"),
        model=usage.get("model", "unknown"),
        operation=usage.get("operation", "unknown"),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        total_tokens=usage.get("total_tokens", 0),
        cached_input_tokens=usage.get(
            "cached_input_tokens", 0
        ),
        reasoning_tokens=usage.get(
            "reasoning_tokens", 0
        ),
        duration_ms=usage.get("duration_ms"),
        provider_request_id=usage.get(
            "provider_request_id"
        ),
        status=usage.get("status", "success"),
        error_type=usage.get("error_type")
    )

    db.add(record)

    return record