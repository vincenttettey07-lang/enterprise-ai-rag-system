import hashlib
import hmac
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import LoginAttempt, LoginRateLimitLock
from .jwt_handler import SECRET_KEY

LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
ACCOUNT_FAILURE_LIMIT = 5
IP_FAILURE_LIMIT = 30


def get_login_limit_keys(
    email: str,
    client_ip: str,
) -> tuple[tuple[str, int], tuple[str, int]]:
    identifiers = (
        (f"account:{email}", ACCOUNT_FAILURE_LIMIT),
        (f"ip:{client_ip}", IP_FAILURE_LIMIT),
    )
    return tuple(
        (
            hmac.new(
                SECRET_KEY.encode("utf-8"),
                identifier.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest(),
            limit,
        )
        for identifier, limit in identifiers
    )


def get_login_retry_after(
    db: Session,
    limit_keys: tuple[tuple[str, int], ...],
    now: datetime | None = None,
) -> int | None:
    now = now or datetime.now(timezone.utc)
    cutoff = now - LOGIN_FAILURE_WINDOW
    retry_after = 0

    for identifier_hash, limit in limit_keys:
        attempts = db.query(func.count(LoginAttempt.id)).filter(
            LoginAttempt.identifier_hash == identifier_hash,
            LoginAttempt.created_at >= cutoff,
        ).scalar()
        if attempts < limit:
            continue

        oldest_attempt = db.query(LoginAttempt.created_at).filter(
            LoginAttempt.identifier_hash == identifier_hash,
            LoginAttempt.created_at >= cutoff,
        ).order_by(LoginAttempt.created_at.asc()).first()
        if oldest_attempt is None:
            continue

        expires_at = oldest_attempt[0]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        retry_after = max(
            retry_after,
            math.ceil(
                (expires_at + LOGIN_FAILURE_WINDOW - now).total_seconds()
            ),
        )

    return retry_after or None


def reserve_login_attempt(
    db: Session,
    limit_keys: tuple[tuple[str, int], ...],
    now: datetime | None = None,
) -> int | None:
    now = now or datetime.now(timezone.utc)
    lock_updated = db.query(LoginRateLimitLock).filter(
        LoginRateLimitLock.id == 1
    ).update(
        {LoginRateLimitLock.id: 1},
        synchronize_session=False,
    )
    if lock_updated != 1:
        db.rollback()
        raise RuntimeError(
            "Login rate-limit lock is missing; apply database migrations."
        )

    retry_after = get_login_retry_after(db, limit_keys, now=now)
    if retry_after is not None:
        db.rollback()
        return retry_after

    db.query(LoginAttempt).filter(
        LoginAttempt.created_at < now - timedelta(days=1)
    ).delete(synchronize_session=False)
    db.add_all(
        LoginAttempt(identifier_hash=identifier_hash, created_at=now)
        for identifier_hash, _ in limit_keys
    )
    db.commit()
    return None


def clear_account_login_failures(
    db: Session,
    account_identifier_hash: str,
) -> None:
    lock_updated = db.query(LoginRateLimitLock).filter(
        LoginRateLimitLock.id == 1
    ).update(
        {LoginRateLimitLock.id: 1},
        synchronize_session=False,
    )
    if lock_updated != 1:
        db.rollback()
        raise RuntimeError(
            "Login rate-limit lock is missing; apply database migrations."
        )

    db.query(LoginAttempt).filter(
        LoginAttempt.identifier_hash == account_identifier_hash
    ).delete(synchronize_session=False)
