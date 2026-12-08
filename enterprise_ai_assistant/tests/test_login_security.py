from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.auth import routes as auth_routes
from backend.auth.login_rate_limit import (
    ACCOUNT_FAILURE_LIMIT,
    IP_FAILURE_LIMIT,
    LOGIN_FAILURE_WINDOW,
    get_login_limit_keys,
    get_login_retry_after,
    reserve_login_attempt,
)
from backend.database import Base
from backend.models import LoginAttempt, LoginRateLimitLock, User


@pytest.fixture
def login_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    session.add(LoginRateLimitLock(id=1))
    session.commit()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def make_request(client_ip="203.0.113.10"):
    return auth_routes.Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": "/auth/login",
            "raw_path": b"/auth/login",
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": (client_ip, 50000),
            "http_version": "1.1",
            "state": {"request_id": "test-request"},
        }
    )


def login(db, email, password="wrong-password", client_ip="203.0.113.10"):
    return auth_routes.login_user(
        make_request(client_ip),
        SimpleNamespace(username=email, password=password),
        db,
    )


def test_login_is_rate_limited_by_account_across_client_ips(
    login_db,
    monkeypatch,
):
    monkeypatch.setattr(auth_routes, "verify_password", lambda *_: False)

    for attempt in range(ACCOUNT_FAILURE_LIMIT):
        with pytest.raises(HTTPException) as error:
            login(
                login_db,
                "employee@example.test",
                client_ip=f"203.0.113.{attempt + 10}",
            )
        assert error.value.status_code == 401

    with pytest.raises(HTTPException) as error:
        login(
            login_db,
            "employee@example.test",
            client_ip="203.0.113.99",
        )

    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"]
    assert error.value.detail == (
        "Too many login attempts. Please try again later."
    )


def test_login_is_rate_limited_by_client_ip_across_accounts(
    login_db,
    monkeypatch,
):
    monkeypatch.setattr(auth_routes, "verify_password", lambda *_: False)

    for attempt in range(IP_FAILURE_LIMIT):
        with pytest.raises(HTTPException) as error:
            login(
                login_db,
                f"employee-{attempt}@example.test",
            )
        assert error.value.status_code == 401

    with pytest.raises(HTTPException) as error:
        login(login_db, "another-employee@example.test")

    assert error.value.status_code == 429


def test_login_failure_response_does_not_disclose_inactive_accounts(
    login_db,
    monkeypatch,
):
    inactive_user = User(
        full_name="Inactive",
        email="inactive@example.test",
        hashed_password="stored-password-hash",
        role="employee",
        is_active=False,
    )
    login_db.add(inactive_user)
    login_db.commit()
    verified_hashes = []

    def verify_password(_password, password_hash):
        verified_hashes.append(password_hash)
        return True

    monkeypatch.setattr(auth_routes, "verify_password", verify_password)

    responses = []
    for email in ("missing@example.test", "inactive@example.test"):
        with pytest.raises(HTTPException) as error:
            login(login_db, email)
        responses.append((error.value.status_code, error.value.detail))

    assert responses == [
        (401, "Incorrect email or password"),
        (401, "Incorrect email or password"),
    ]
    assert verified_hashes[0] == auth_routes._DUMMY_PASSWORD_HASH
    assert verified_hashes[1] == inactive_user.hashed_password


def test_successful_login_clears_account_attempts(login_db, monkeypatch):
    user = User(
        full_name="Employee",
        email="employee@example.test",
        hashed_password="stored-password-hash",
        role="employee",
        is_active=True,
    )
    login_db.add(user)
    login_db.commit()
    limit_keys = get_login_limit_keys(
        user.email,
        "203.0.113.10",
    )
    for _ in range(2):
        assert reserve_login_attempt(login_db, limit_keys) is None

    monkeypatch.setattr(auth_routes, "verify_password", lambda *_: True)
    monkeypatch.setattr(
        auth_routes,
        "create_access_token",
        lambda _payload: "test-token",
    )

    response = login(
        login_db,
        user.email,
        password="correct-password",
    )

    assert response == {
        "access_token": "test-token",
        "token_type": "bearer",
    }
    assert login_db.query(LoginAttempt).filter_by(
        identifier_hash=limit_keys[0][0]
    ).count() == 0
    assert login_db.query(LoginAttempt).filter_by(
        identifier_hash=limit_keys[1][0]
    ).count() == 3


def test_login_retry_after_expires_with_the_oldest_failure(login_db):
    now = datetime.now(timezone.utc)
    limit_keys = get_login_limit_keys(
        "employee@example.test",
        "203.0.113.10",
    )
    for _ in range(ACCOUNT_FAILURE_LIMIT):
        assert reserve_login_attempt(login_db, limit_keys, now=now) is None

    retry_after = get_login_retry_after(
        login_db,
        limit_keys,
        now=now + LOGIN_FAILURE_WINDOW - timedelta(seconds=2),
    )

    assert retry_after == 2
    assert login_db.query(LoginAttempt).count() == ACCOUNT_FAILURE_LIMIT * 2


def test_login_limit_storage_does_not_retain_raw_identifiers(login_db):
    email = "private.employee@example.test"
    client_ip = "203.0.113.10"
    limit_keys = get_login_limit_keys(email, client_ip)
    assert reserve_login_attempt(login_db, limit_keys) is None

    stored_hashes = {
        row.identifier_hash for row in login_db.query(LoginAttempt).all()
    }

    assert stored_hashes == {key_hash for key_hash, _ in limit_keys}
    assert email not in repr(stored_hashes)
    assert client_ip not in repr(stored_hashes)
