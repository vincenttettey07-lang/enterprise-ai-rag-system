from fastapi import APIRouter, Depends

from sqlalchemy.orm import Session

from ..models import User, Department
from ..database import get_db
from ..auth.dependencies import require_admin
from sqlalchemy import func
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Body
)
from ..models import (
    User,
    ModelUsage,
    AuditEvent,
    BackgroundJob,
    CustomRole,
    Permission,
    RolePermission,
    Document,
)
from ..jobs.queue import utc_now

from ..schemas import (
    AdminUserUpdate,
    AdminUserRead,
    EmployeeInvitationCreate,
    EmployeeInvitationCreated,
    DepartmentCreate,
    DepartmentRead,
    CustomRoleCreate,
    CustomRoleRead,
    RolePermissionsUpdate,
)
from ..auth.dependencies import require_admin
from ..observability import record_audit_event
from ..models import UserInvitation
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from sqlalchemy.exc import IntegrityError

router  = APIRouter(
    prefix = "/admin",
    tags=["Administrator"]
)

@router.get("/dashboard")
def admin_dashboard(
    admin: User = Depends(require_admin)
):

    return{
        "message": "Welcome to administrator dashboard",
        "admin_name": admin.full_name,
        "role": admin.role
    }
        


@router.get(
    "/users",
    response_model=list[AdminUserRead]
)
def get_all_users(
    role: str | None = None,
    department_id: int | None = None,
    is_active: bool | None = None,

    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    query = db.query(User)

    # Filter by role.
    if role:

        if role not in ["admin", "employee"]:
            raise HTTPException(
                status_code=400,
                detail="Invalid user role."
            )

        query = query.filter(
            User.role == role
        )

    # Filter by department.
    if department_id is not None:

        query = query.filter(
            User.department_id == department_id
        )

    # Filter active and inactive accounts.
    if is_active is not None:

        query = query.filter(
            User.is_active == is_active
        )

    users = (
        query
        .order_by(User.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return users
@router.get("/analytics/overview")
def get_analytics_overview(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):

    # 1. Count model calls.
    total_model_calls = (
        db.query(func.count(ModelUsage.id))
        .scalar() or 0
    )

    # 2. Calculate total token usage.
    total_input_tokens = (
        db.query(
            func.coalesce(
                func.sum(ModelUsage.input_tokens),
                0
            )
        ).scalar()
    )

    total_output_tokens = (
        db.query(
            func.coalesce(
                func.sum(ModelUsage.output_tokens),
                0
            )
        ).scalar()
    )

    total_tokens = (
        db.query(
            func.coalesce(
                func.sum(ModelUsage.total_tokens),
                0
            )
        ).scalar()
    )

    # 3. Calculate average model execution time.
    average_model_latency = (
        db.query(
            func.avg(ModelUsage.duration_ms)
        )
        .filter(
            ModelUsage.status == "success",
            ModelUsage.duration_ms.isnot(None)
        )
        .scalar()
    )

    # 4. Count unsuccessful audit events.
    failed_actions = (
        db.query(func.count(AuditEvent.id))
        .filter(
            AuditEvent.outcome == "failure"
        )
        .scalar() or 0
    )

    # 5. Group model usage by operation.
    operation_rows = (
        db.query(
            ModelUsage.operation,
            func.count(ModelUsage.id),
            func.sum(ModelUsage.total_tokens)
        )
        .group_by(ModelUsage.operation)
        .all()
    )

    operations = [
        {
            "operation": row[0],
            "calls": row[1],
            "total_tokens": row[2] or 0
        }
        for row in operation_rows
    ]

    # 6. Get the most recent audit events.
    recent_events = (
        db.query(AuditEvent)
        .order_by(
            AuditEvent.created_at.desc()
        )
        .limit(20)
        .all()
    )

    return {

        "model_usage": {
            "total_calls": total_model_calls,
            "input_tokens": total_input_tokens,
            "output_tokens": total_output_tokens,
            "total_tokens": total_tokens,
            "average_latency_ms": (
                round(float(average_model_latency), 2)
                if average_model_latency is not None
                else 0
            )
        },

        "failed_audit_actions": failed_actions,

        "operations": operations,

        "recent_audit_events": [
            {
                "id": event.id,
                "actor_user_id": event.actor_user_id,
                "action": event.action,
                "resource_type": event.resource_type,
                "resource_id": event.resource_id,
                "outcome": event.outcome,
                "request_id": event.request_id,
                "created_at": event.created_at
            }
            for event in recent_events
        ]
    }

@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: int,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    job = (
        db.query(BackgroundJob)
        .filter(
            BackgroundJob.id == job_id
        )
        .first()
    )

    if not job:
        raise HTTPException(
            status_code=404,
            detail="Background job not found."
        )

    return {
        "job_id": job.id,

        "job_type": job.job_type,

        "resource_type": job.resource_type,

        "resource_id": job.resource_id,

        "status": job.status,

        "stage": job.stage,

        "progress": job.progress,

        "attempts": job.attempts,

        "max_attempts": job.max_attempts,

        "last_error": job.last_error,

        "created_at": job.created_at,

        "started_at": job.started_at,

        "finished_at": job.finished_at,

        "updated_at": job.updated_at
    }

@router.get("/jobs")
def get_recent_jobs(
    job_status: str | None = None,

    limit: int = Query(
        default=50,
        ge=1,
        le=100
    ),

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    valid_statuses = [
        "queued",
        "running",
        "succeeded",
        "failed"
    ]

    if (
        job_status is not None
        and job_status not in valid_statuses
    ):

        raise HTTPException(
            status_code=400,
            detail="Invalid job status."
        )

    query = db.query(BackgroundJob)

    if job_status:
        query = query.filter(
            BackgroundJob.status == job_status
        )

    jobs = (
        query
        .order_by(
            BackgroundJob.created_at.desc()
        )
        .limit(limit)
        .all()
    )

    return [
        {
            "id": job.id,
            "job_type": job.job_type,
            "resource_type": job.resource_type,
            "resource_id": job.resource_id,
            "status": job.status,
            "stage": job.stage,
            "progress": job.progress,
            "attempts": job.attempts,
            "max_attempts": job.max_attempts,
            "last_error": job.last_error,
            "created_at": job.created_at,
            "started_at": job.started_at,
            "finished_at": job.finished_at
        }
        for job in jobs
    ]

@router.post(
    "/users/invitations",
    response_model=EmployeeInvitationCreated,
    status_code=201,
)
def create_employee_invitation(
    invitation_data: EmployeeInvitationCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    email = str(invitation_data.email).strip().lower()
    existing_user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()
    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        )

    department_id = invitation_data.department_id
    if department_id is not None:
        department = db.get(Department, department_id)
        if department is None or not department.is_active:
            raise HTTPException(
                status_code=400,
                detail="The selected department does not exist or is inactive.",
            )

    custom_role_id = invitation_data.custom_role_id
    if custom_role_id is None:
        employee_role = db.query(CustomRole).filter(
            CustomRole.name == "Employee",
            CustomRole.is_active.is_(True),
        ).first()
        if employee_role is None:
            raise HTTPException(
                status_code=409,
                detail="The default Employee role is not configured.",
            )
        custom_role_id = employee_role.id
    else:
        custom_role = db.get(CustomRole, custom_role_id)
        if custom_role is None or not custom_role.is_active:
            raise HTTPException(
                status_code=400,
                detail="The selected custom role does not exist or is inactive.",
            )

    now = datetime.now(timezone.utc)
    invitation = db.query(UserInvitation).filter(
        func.lower(UserInvitation.email) == email
    ).first()
    if invitation is not None and invitation.accepted_at is not None:
        raise HTTPException(
            status_code=409,
            detail="This invitation has already been accepted.",
        )

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    expires_at = now + timedelta(days=7)
    if invitation is None:
        invitation = UserInvitation(
            email=email,
            created_at=now,
        )

    invitation.full_name = invitation_data.full_name.strip()
    invitation.token_hash = token_hash
    invitation.invited_by_id = admin.id
    invitation.department_id = department_id
    invitation.custom_role_id = custom_role_id
    invitation.created_at = now
    invitation.expires_at = expires_at
    invitation.accepted_at = None
    invitation.revoked_at = None
    if invitation.id is None:
        db.add(invitation)

    try:
        db.flush()
        record_audit_event(
            db=db,
            actor_user_id=admin.id,
            request_id=None,
            action="user.invited",
            outcome="success",
            resource_type="user_invitation",
            resource_id=str(invitation.id),
            details={
                "department_id": department_id,
                "custom_role_id": custom_role_id,
            },
        )
        db.commit()
        db.refresh(invitation)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An invitation for this email could not be created.",
        ) from exc

    return {
        "id": invitation.id,
        "email": invitation.email,
        "expires_at": invitation.expires_at,
        "token": token,
    }

@router.patch(
"/users/{user_id}",
response_model=AdminUserRead
)
def update_company_user(
    user_id: int,

    user_data: AdminUserUpdate,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    # 1. Find the target account.
    target_user = db.get(
        User,
        user_id
    )

    if target_user is None:

        raise HTTPException(
            status_code=404,
            detail="User account not found."
        )

    changes = user_data.model_dump(
        exclude_unset=True
    )

    if not changes:

        raise HTTPException(
            status_code=400,
            detail="No update fields were provided."
        )

    if (
        target_user.id == admin.id
        and "is_active" in changes
        and changes["is_active"] is False
    ):
        raise HTTPException(
            status_code=409,
            detail="Administrators cannot deactivate their own account.",
        )

    # 2. Required values cannot be explicitly cleared.
    if "role" in changes and changes["role"] is None:

        raise HTTPException(
            status_code=400,
            detail="User role cannot be empty."
        )

    if "is_active" in changes and changes["is_active"] is None:

        raise HTTPException(
            status_code=400,
            detail="Account status cannot be empty."
        )

    if "full_name" in changes and changes["full_name"] is None:

        raise HTTPException(
            status_code=400,
            detail="Full name cannot be empty."
        )

    # 3. Validate a new department assignment.
    new_department_id = changes.get(
        "department_id",
        target_user.department_id
    )

    if new_department_id is not None:

        department = db.get(
            Department,
            new_department_id
        )

        if department is None or not department.is_active:

            raise HTTPException(
                status_code=400,
                detail="The selected department does not exist or is inactive."
            )

    if "custom_role_id" in changes and changes["custom_role_id"] is not None:
        custom_role = db.get(CustomRole, changes["custom_role_id"])
        if custom_role is None or not custom_role.is_active:
            raise HTTPException(
                status_code=400,
                detail="The selected custom role does not exist or is inactive.",
            )

    # 4. Protect the last active administrator.
    new_role = changes.get(
        "role",
        target_user.role
    )

    new_active_status = changes.get(
        "is_active",
        target_user.is_active
    )

    removing_active_admin = (
        target_user.role == "admin"
        and target_user.is_active
        and (
            new_role != "admin"
            or new_active_status is False
        )
    )

    if removing_active_admin:

        remaining_admins = (
            db.query(User)
            .filter(
                User.role == "admin",
                User.is_active.is_(True),
                User.id != target_user.id
            )
            .count()
        )

        if remaining_admins == 0:

            raise HTTPException(
                status_code=409,
                detail=(
                    "You cannot deactivate or demote "
                    "the last active administrator."
                )
            )

    # 5. Apply the requested changes.
    old_values = {
        "role": target_user.role,
        "department_id": target_user.department_id,
        "is_active": target_user.is_active
    }

    try:

        for field, value in changes.items():

            if field == "full_name":
                value = value.strip()

            setattr(
                target_user,
                field,
                value
            )

        # 6. Record the change without storing sensitive data.
        record_audit_event(
            db=db,
            actor_user_id=admin.id,
            request_id=None,
            action="user.updated",
            outcome="success",
            resource_type="user",
            resource_id=str(target_user.id),
            details={
                "previous_values": old_values,
                "new_values": {
                    "role": target_user.role,
                    "department_id": target_user.department_id,
                    "is_active": target_user.is_active
                }
            }
        )

        db.commit()

        db.refresh(target_user)

        return target_user

    except Exception:

        db.rollback()

        raise

@router.post(
    "/departments",
    response_model=DepartmentRead,
    status_code=201
)
def create_department(
    department_data: DepartmentCreate,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    # Check names without considering letter case.
    existing_name = (
        db.query(Department)
        .filter(
            func.lower(Department.name)
            == department_data.name.lower()
        )
        .first()
    )

    existing_code = (
        db.query(Department)
        .filter(
            Department.code
            == department_data.code
        )
        .first()
    )

    if existing_name or existing_code:

        raise HTTPException(
            status_code=409,
            detail="Department name or code already exists."
        )

    department = Department(
        name=department_data.name,
        code=department_data.code,
        description=department_data.description,
        is_active=True
    )

    try:

        db.add(department)

        db.flush()

        record_audit_event(
            db=db,
            actor_user_id=admin.id,
            request_id=None,
            action="department.created",
            outcome="success",
            resource_type="department",
            resource_id=str(department.id),
            details={
                "department_code": department.code
            }
        )

        db.commit()

        db.refresh(department)

        return department

    except Exception:

        db.rollback()

        raise

@router.get(
    "/departments",
    response_model=list[DepartmentRead]
)
def get_departments(
    include_inactive: bool = False,

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    query = db.query(Department)

    if not include_inactive:

        query = query.filter(
            Department.is_active.is_(True)
        )

    return (
        query
        .order_by(Department.name.asc())
        .all()
    )

@router.patch("/departments/{department_id}/status")
def update_department_status(
    department_id: int,

    is_active: bool = Body(
        ...,
        embed=True
    ),

    admin: User = Depends(require_admin),

    db: Session = Depends(get_db)
):

    department = db.get(
        Department,
        department_id
    )

    if department is None:

        raise HTTPException(
            status_code=404,
            detail="Department not found."
        )

    if (
        department.is_active
        and not is_active
    ):

        active_members = (
            db.query(User)
            .filter(
                User.department_id == department.id,
                User.is_active.is_(True)
            )
            .count()
        )

        if active_members:

            raise HTTPException(
                status_code=409,
                detail=(
                    "Reassign or deactivate the department's "
                    "active employees before deactivating it."
                )
            )

    previous_status = department.is_active

    department.is_active = is_active

    record_audit_event(
        db=db,
        actor_user_id=admin.id,
        request_id=None,
        action="department.status_changed",
        outcome="success",
        resource_type="department",
        resource_id=str(department.id),
        details={
            "previous_status": previous_status,
            "new_status": is_active
        }
    )

    db.commit()

    return {
        "department_id": department.id,
        "name": department.name,
        "is_active": department.is_active
    }


@router.patch("/departments/{department_id}")
def update_department(
    department_id: int,
    department_data: DepartmentCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="Department not found.")

    duplicate = db.query(Department).filter(
        Department.id != department_id,
        (
            (func.lower(Department.name) == department_data.name.lower())
            | (Department.code == department_data.code)
        ),
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Department name or code already exists.")

    department.name = department_data.name
    department.code = department_data.code
    department.description = department_data.description
    record_audit_event(
        db=db,
        actor_user_id=admin.id,
        action="department.updated",
        outcome="success",
        resource_type="department",
        resource_id=str(department.id),
        details={"name": department.name, "code": department.code},
    )
    db.commit()
    db.refresh(department)
    return department


@router.get("/roles", response_model=list[CustomRoleRead])
def get_roles(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.query(CustomRole).order_by(CustomRole.name.asc()).all()


@router.post("/roles", response_model=CustomRoleRead, status_code=201)
def create_role(
    role_data: CustomRoleCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    existing = db.query(CustomRole).filter(func.lower(CustomRole.name) == role_data.name.lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail="A role with this name already exists.")
    role = CustomRole(
        name=role_data.name.strip(),
        description=role_data.description,
        is_active=True,
        is_system_role=False,
    )
    db.add(role)
    db.flush()
    record_audit_event(
        db=db,
        actor_user_id=admin.id,
        action="role.created",
        outcome="success",
        resource_type="role",
        resource_id=str(role.id),
        details={"name": role.name},
    )
    db.commit()
    db.refresh(role)
    return role


@router.get("/permissions")
def get_permissions(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    permissions = db.query(Permission).order_by(Permission.code.asc()).all()
    return [
        {"code": permission.code, "description": permission.description}
        for permission in permissions
    ]


@router.get("/roles/{role_id}/permissions")
def get_role_permissions(
    role_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    role = db.get(CustomRole, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")
    permissions = (
        db.query(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .filter(RolePermission.role_id == role.id)
        .order_by(Permission.code.asc())
        .all()
    )
    return {
        "role_id": role.id,
        "permission_codes": [code for (code,) in permissions],
    }


@router.put("/roles/{role_id}/permissions")
def update_role_permissions(
    role_id: int,
    permission_data: RolePermissionsUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    role = db.get(CustomRole, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")

    unknown = set(permission_data.permission_codes)
    permissions = db.query(Permission).filter(Permission.code.in_(unknown)).all()
    if len(permissions) != len(unknown):
        raise HTTPException(status_code=400, detail="One or more permission codes are invalid.")

    if role.is_system_role:
        essential = {"knowledge.search"}
        requested = {permission.code for permission in permissions}
        if not essential.issubset(requested):
            raise HTTPException(
                status_code=409,
                detail="Protected system roles must keep knowledge.search.",
            )

    db.query(RolePermission).filter(RolePermission.role_id == role.id).delete(
        synchronize_session=False
    )
    db.add_all([
        RolePermission(role_id=role.id, permission_id=permission.id)
        for permission in permissions
    ])
    record_audit_event(
        db=db,
        actor_user_id=admin.id,
        action="role.permissions_updated",
        outcome="success",
        resource_type="role",
        resource_id=str(role.id),
        details={"permission_codes": sorted(permission.code for permission in permissions)},
    )
    db.commit()
    return {
        "role_id": role.id,
        "permission_codes": sorted(permission.code for permission in permissions),
    }


@router.patch("/roles/{role_id}/status")
def update_role_status(
    role_id: int,
    is_active: bool = Body(..., embed=True),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    role = db.get(CustomRole, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")
    if role.is_system_role and not is_active:
        raise HTTPException(status_code=409, detail="Protected system roles cannot be deactivated.")
    if not is_active:
        active_users = db.query(User).filter(
            User.custom_role_id == role.id,
            User.is_active.is_(True),
        ).count()
        if active_users:
            raise HTTPException(
                status_code=409,
                detail="Reassign active employees before deactivating this role.",
            )
    role.is_active = is_active
    record_audit_event(
        db=db,
        actor_user_id=admin.id,
        action="role.status_changed",
        outcome="success",
        resource_type="role",
        resource_id=str(role.id),
        details={"is_active": is_active},
    )
    db.commit()
    return {"role_id": role.id, "is_active": role.is_active}


@router.patch("/users/{user_id}/role")
def assign_user_role(
    user_id: int,
    custom_role_id: int = Body(..., embed=True),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User account not found.")
    role = db.get(CustomRole, custom_role_id)
    if role is None or not role.is_active:
        raise HTTPException(status_code=400, detail="The selected role does not exist or is inactive.")
    user.custom_role_id = role.id
    record_audit_event(
        db=db,
        actor_user_id=admin.id,
        action="user.role_changed",
        outcome="success",
        resource_type="user",
        resource_id=str(user.id),
        details={"custom_role_id": role.id},
    )
    db.commit()
    db.refresh(user)
    return {"user_id": user.id, "custom_role_id": user.custom_role_id}


@router.post("/jobs/{job_id}/retry")
def retry_failed_job(
    job_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    job = db.get(BackgroundJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Background job not found.")
    if job.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed jobs can be retried.")

    job.status = "queued"
    job.stage = "retry_requested"
    job.progress = 0
    job.attempts = 0
    job.available_at = utc_now()
    job.locked_by = None
    job.lease_expires_at = None
    job.last_error = None
    job.started_at = None
    job.finished_at = None
    job.updated_at = utc_now()
    db.commit()
    return {"job_id": job.id, "status": job.status, "stage": job.stage}


@router.post("/jobs/{job_id}/cancel")
def cancel_queued_job(
    job_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    job = db.get(BackgroundJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Background job not found.")
    if job.status != "queued":
        raise HTTPException(
            status_code=409,
            detail="Only queued jobs can be cancelled safely.",
        )

    now = utc_now()
    job.status = "failed"
    job.stage = "cancelled"
    job.last_error = "Cancelled by administrator"
    job.finished_at = now
    job.updated_at = now
    job.locked_by = None
    job.lease_expires_at = None

    if job.resource_type == "document" and job.resource_id:
        document = db.get(Document, int(job.resource_id))
        if document and document.status == "processing":
            document.status = "failed"
    db.commit()
    return {"job_id": job.id, "status": "cancelled"}