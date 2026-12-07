from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from backend.admin.routes import create_employee_invitation
from backend.auth.routes import accept_employee_invitation
from backend.auth.security import verify_password
from backend.database import Base
from backend.models import CustomRole, User, UserInvitation
from backend.rbac import seed_rbac
from backend.schemas import EmployeeInvitationAccept, EmployeeInvitationCreate


@pytest.fixture
def invitation_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    seed_rbac(session)

    admin = User(
        full_name="Company Admin",
        email="admin@company.com",
        hashed_password="unused",
        role="admin",
        is_active=True,
    )
    session.add(admin)
    session.commit()

    try:
        yield session, admin
    finally:
        session.close()
        engine.dispose()


def make_invitation(db, admin, email="employee@company.com"):
    return create_employee_invitation(
        EmployeeInvitationCreate(
            full_name="New Employee",
            email=email,
        ),
        admin,
        db,
    )


def make_request():
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": "/auth/invitations/accept",
            "raw_path": b"/auth/invitations/accept",
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("testclient", 50000),
            "http_version": "1.1",
            "state": {},
        }
    )


def test_employee_sets_password_and_invitation_is_one_time(invitation_context):
    db, admin = invitation_context
    invitation = make_invitation(db, admin)

    created_user = accept_employee_invitation(
        EmployeeInvitationAccept(
            token=invitation["token"],
            password="employee-created-password",
        ),
        make_request(),
        db,
    )

    assert created_user.email == "employee@company.com"
    assert verify_password(
        "employee-created-password",
        created_user.hashed_password,
    )
    assert not verify_password("different-password", created_user.hashed_password)
    with pytest.raises(HTTPException) as error:
        accept_employee_invitation(
            EmployeeInvitationAccept(
                token=invitation["token"],
                password="another-password",
            ),
            make_request(),
            db,
        )
    assert error.value.status_code == 400


def test_reissuing_invitation_invalidates_previous_token(invitation_context):
    db, admin = invitation_context
    first = make_invitation(db, admin)
    second = make_invitation(db, admin)

    assert first["token"] != second["token"]
    with pytest.raises(HTTPException) as error:
        accept_employee_invitation(
            EmployeeInvitationAccept(
                token=first["token"],
                password="employee-created-password",
            ),
            make_request(),
            db,
        )
    assert error.value.status_code == 400

    created_user = accept_employee_invitation(
        EmployeeInvitationAccept(
            token=second["token"],
            password="employee-created-password",
        ),
        make_request(),
        db,
    )
    assert created_user.email == "employee@company.com"


def test_expired_invitation_cannot_be_accepted(invitation_context):
    db, admin = invitation_context
    invitation = make_invitation(db, admin)
    stored_invitation = db.query(UserInvitation).filter_by(
        email="employee@company.com"
    ).one()
    stored_invitation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()

    with pytest.raises(HTTPException) as error:
        accept_employee_invitation(
            EmployeeInvitationAccept(
                token=invitation["token"],
                password="employee-created-password",
            ),
            make_request(),
            db,
        )
    assert error.value.status_code == 400
    assert db.query(User).filter_by(email="employee@company.com").first() is None


def test_invitation_rejects_inactive_role(invitation_context):
    db, admin = invitation_context
    invitation = make_invitation(db, admin)
    role = db.query(CustomRole).filter_by(name="Employee").one()
    role.is_active = False
    db.commit()

    with pytest.raises(HTTPException) as error:
        accept_employee_invitation(
            EmployeeInvitationAccept(
                token=invitation["token"],
                password="employee-created-password",
            ),
            make_request(),
            db,
        )
    assert error.value.status_code == 409
    assert db.query(User).filter_by(email="employee@company.com").first() is None
