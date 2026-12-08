from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timezone
import hashlib
import os
import secrets
from ..database import get_db
from ..models import User
from .jwt_handler import SECRET_KEY, create_access_token
from ..schemas import (
    EmployeeInvitationAccept,
    UserCreate,
    UserRead,
)
from .security import verify_password, hash_password
from .dependencies import get_current_user
from fastapi import Request
from ..observability import record_audit_event
from ..models import (
    Document,
    ConversationMessage,
    CustomRole,
    Department,
    UserInvitation,
)
from ..rag.permissions import can_access_document
from .login_rate_limit import (
    clear_account_login_failures,
    get_login_limit_keys,
    reserve_login_attempt,
)

_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

@router.post("/register", response_model=UserRead,status_code=status.HTTP_201_CREATED)
def register_user(
    user_data: UserCreate,
    db: Session = Depends(get_db)
):
    registration_enabled = os.getenv(
        "ALLOW_PUBLIC_REGISTRATION",
        "false"
    ).lower() in ("true", "1", "yes")

    if not registration_enabled:

        raise HTTPException(
            status_code=403,
            detail=(
                "Public registration is disabled. "
                "Contact your company administrator "
                "for an account."
            )
        )

    existing_user = db.query(User).filter(
        User.email == user_data.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    employee_role = db.query(CustomRole).filter(
        CustomRole.name == "Employee",
        CustomRole.is_active.is_(True),
    ).first()

    new_user = User(
        full_name=user_data.full_name,
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        role="employee",
        custom_role_id=employee_role.id if employee_role else None,
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user


@router.post(
    "/invitations/accept",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def accept_employee_invitation(
    invitation_data: EmployeeInvitationAccept,
    http_request: Request,
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    token_hash = hashlib.sha256(
        invitation_data.token.encode("utf-8")
    ).hexdigest()
    invitation = db.query(UserInvitation).filter(
        UserInvitation.token_hash == token_hash,
        UserInvitation.accepted_at.is_(None),
        UserInvitation.revoked_at.is_(None),
    ).first()
    if invitation is None:
        raise HTTPException(
            status_code=400,
            detail="This invitation is invalid, expired, or already used.",
        )

    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail="This invitation is invalid, expired, or already used.",
        )

    existing_user = db.query(User).filter(
        func.lower(User.email) == invitation.email.lower()
    ).first()
    if existing_user is not None:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        )

    department_id = invitation.department_id
    if department_id is not None:
        department = db.get(Department, department_id)
        if department is None or not department.is_active:
            raise HTTPException(
                status_code=409,
                detail=(
                    "The invited department is no longer available. "
                    "Contact your administrator for a new invitation."
                ),
            )

    employee_role = db.get(CustomRole, invitation.custom_role_id)
    if employee_role is None or not employee_role.is_active:
        raise HTTPException(
            status_code=409,
            detail=(
                "The invited role is no longer available. "
                "Contact your administrator for a new invitation."
            ),
        )

    claimed = db.query(UserInvitation).filter(
        UserInvitation.id == invitation.id,
        UserInvitation.accepted_at.is_(None),
        UserInvitation.revoked_at.is_(None),
        UserInvitation.expires_at > now,
    ).update(
        {UserInvitation.accepted_at: now},
        synchronize_session=False,
    )
    if claimed != 1:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="This invitation is invalid, expired, or already used.",
        )

    new_user = User(
        full_name=invitation.full_name,
        email=invitation.email,
        hashed_password=hash_password(invitation_data.password),
        role="employee",
        is_active=True,
        department_id=department_id,
        custom_role_id=employee_role.id,
    )
    db.add(new_user)

    try:
        db.flush()
        record_audit_event(
            db=db,
            actor_user_id=new_user.id,
            request_id=getattr(http_request.state, "request_id", None),
            action="auth.invitation_accepted",
            outcome="success",
            resource_type="user",
            resource_id=str(new_user.id),
            details={"invitation_id": invitation.id},
        )
        db.commit()
        db.refresh(new_user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        ) from exc

    return new_user



@router.post("/login")
def login_user(
    http_request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    email = form_data.username.strip().lower()
    client_ip = (
        http_request.client.host
        if http_request.client is not None
        else "unknown"
    )
    limit_keys = get_login_limit_keys(email, client_ip)
    retry_after = reserve_login_attempt(db, limit_keys)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.query(User).filter(
        User.email == email
    ).first()
    password_is_valid = verify_password(
        form_data.password,
        user.hashed_password if user is not None else _DUMMY_PASSWORD_HASH,
    )

    if user is None or not password_is_valid or not user.is_active:
        record_audit_event(
            db=db,
            actor_user_id=user.id if user is not None else None,
            request_id=getattr(
                http_request.state,
                "request_id",
                None
            ),
            action="auth.login_failed",
            outcome="failure",
            resource_type="authentication",
            resource_id=str(user.id) if user is not None else None,
            details={
                "reason": (
                    "inactive_account"
                    if user is not None and not user.is_active
                    else "invalid_credentials"
                )
            }
        )

        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    access_token = create_access_token({
        "sub": str(user.id)
    })

    clear_account_login_failures(db, limit_keys[0][0])
    record_audit_event(
            db=db,
            actor_user_id=user.id,
            request_id=getattr(
                http_request.state,
                "request_id",
                None
            ),
            action="auth.login_success",
            outcome="success",
            resource_type="user",
            resource_id=str(user.id),
            details={
                "role": user.role
            }
        )
    
    db.commit()

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
    


@router.get("/me", response_model=UserRead)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):

    return current_user

def can_display_message(
    message: ConversationMessage,
    current_user: User,
    db: Session
):
    """
    Check whether all source documents referenced by
    a saved assistant response remain accessible.
    """

    if message.role != "assistant":
        return True

    sources = message.sources or []

    for source in sources:

        document_id = source.get("document_id")

        if document_id is None:
            continue

        document = db.get(
            Document,
            document_id
        )

        if (
            document is None
            or not can_access_document(
                document,
                current_user,
                db
            )
        ):

            return False

    return True