from sqlalchemy import and_, exists, or_, select

from ..models import (
    User,
    Document,
    Department,
    DocumentDepartmentAccess,
    DocumentRoleAccess,
)

def apply_document_access_filter(query, user: User):
    """
    Apply document access rules to a SQLAlchemy query
    that already includes the Document model.
    """

    # All searches, including administrator searches, exclude retired versions.
    if user.role == "admin":
        return query.filter(
            Document.is_current.is_(True),
            Document.is_deleted.is_(False),
        )

    # Unknown roles must never receive documents.
    if user.role != "employee":
        return query.filter(False)

    if user.department_id is None:
        department_access = False
    else:
        department_access = exists(
            select(1).where(
                DocumentDepartmentAccess.document_id == Document.id,
                DocumentDepartmentAccess.department_id == user.department_id,
            )
        )

    role_access = exists(
        select(1).where(
            DocumentRoleAccess.document_id == Document.id,
            DocumentRoleAccess.role_id == user.custom_role_id,
        )
    ) if user.custom_role_id is not None else False

    # Check that the employee's department is active.
    active_department = exists(
        select(1).where(
            Department.id == user.department_id,
            Department.is_active.is_(True)
        )
    )

    # Check whether the document has been assigned
    # to the employee's department.
    allowed_visibility = or_(
        Document.visibility == "all_employees",
        and_(Document.visibility == "selected_departments", active_department, department_access),
        and_(Document.visibility == "selected_roles", role_access),
        and_(Document.visibility == "departments_and_roles", active_department, department_access, role_access),
        and_(Document.visibility == "admin_only", False),
    )

    return query.filter(
        Document.is_current.is_(True),
        Document.is_deleted.is_(False),
        allowed_visibility,
    )

def can_access_document(
    document: Document,
    user: User,
    db
) -> bool:
    """
    Check access to one document.

    SQLite remains the authority for access decisions.
    """

    if document.is_deleted or not document.is_current:
        return False

    if user.role == "admin":
        return True

    if user.role != "employee":
        return False

    if document.visibility == "all_employees":
        return True

    department_allowed = False
    if user.department_id is not None:
        department_allowed = (
            db.query(DocumentDepartmentAccess.id)
            .join(Department, Department.id == DocumentDepartmentAccess.department_id)
            .filter(
                DocumentDepartmentAccess.document_id == document.id,
                DocumentDepartmentAccess.department_id == user.department_id,
                Department.is_active.is_(True),
            )
            .first()
            is not None
        )

    role_allowed = False
    if user.custom_role_id is not None:
        role_allowed = (
            db.query(DocumentRoleAccess.id)
            .filter(
                DocumentRoleAccess.document_id == document.id,
                DocumentRoleAccess.role_id == user.custom_role_id,
            )
            .first()
            is not None
        )

    if document.visibility == "selected_departments":
        return department_allowed
    if document.visibility == "selected_roles":
        return role_allowed
    if document.visibility == "departments_and_roles":
        return department_allowed and role_allowed
    return False