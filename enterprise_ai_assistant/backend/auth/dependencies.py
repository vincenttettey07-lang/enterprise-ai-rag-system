from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from .jwt_handler import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
        )

    payload = decode_access_token(token)

    if payload is None:
        raise credentials_exception

    user_id = payload.get("sub")

    if user_id is None:
        raise credentials_exception

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        raise credentials_exception

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if user is None or not user.is_active:
        raise credentials_exception

    return user

def require_admin(
        current_user: User = Depends(get_current_user)
):
    if current_user.role != "admin":

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required"
        )
    return current_user


def get_user_permission_codes(db: Session, user: User) -> set[str]:
    if user.role == "admin":
        from ..models import Permission
        return {row.code for row in db.query(Permission.code).all()}

    if user.role != "employee" or user.custom_role_id is None:
        return set()

    from ..models import CustomRole, Permission, RolePermission

    role = db.query(CustomRole).filter(
        CustomRole.id == user.custom_role_id,
        CustomRole.is_active.is_(True),
    ).first()
    if role is None:
        return set()

    return {
        code
        for (code,) in (
            db.query(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id == role.id)
            .all()
        )
    }


def has_permission(db: Session, user: User, permission_code: str) -> bool:
    return permission_code in get_user_permission_codes(db, user)


def require_permission(permission_code: str):
    def dependency(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not has_permission(db, current_user, permission_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required permission: {permission_code}",
            )
        return current_user
    return dependency