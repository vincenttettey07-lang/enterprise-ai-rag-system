from sqlalchemy.orm import Session

from .models import CustomRole, Permission, RolePermission, User


PERMISSION_CODES = {
    "knowledge.search": "Search and answer from authorized company knowledge",
    "documents.upload": "Upload documents",
    "documents.replace": "Replace document versions",
    "documents.delete": "Soft-delete documents",
    "documents.permissions.manage": "Manage document permissions",
    "users.manage": "Manage company users",
    "departments.manage": "Manage departments",
    "roles.manage": "Manage custom roles and permissions",
    "analytics.view": "View administrative analytics",
    "audit.view": "View audit events",
}


def seed_rbac(db: Session) -> None:
    permission_lookup = {}
    for code, description in PERMISSION_CODES.items():
        permission = db.query(Permission).filter(Permission.code == code).first()
        if permission is None:
            permission = Permission(code=code, description=description)
            db.add(permission)
            db.flush()
        permission_lookup[code] = permission

    employee_role = db.query(CustomRole).filter(CustomRole.name == "Employee").first()
    if employee_role is None:
        employee_role = CustomRole(
            name="Employee",
            description="Default role for company employees",
            is_active=True,
            is_system_role=True,
        )
        db.add(employee_role)
        db.flush()

    search_permission = permission_lookup["knowledge.search"]
    existing = db.query(RolePermission).filter(
        RolePermission.role_id == employee_role.id,
        RolePermission.permission_id == search_permission.id,
    ).first()
    if existing is None:
        db.add(RolePermission(role_id=employee_role.id, permission_id=search_permission.id))

    db.query(User).filter(
        User.role == "employee",
        User.custom_role_id.is_(None),
    ).update(
        {User.custom_role_id: employee_role.id},
        synchronize_session=False,
    )

    db.commit()
