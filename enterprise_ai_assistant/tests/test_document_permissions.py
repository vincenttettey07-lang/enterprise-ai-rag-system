from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base

from backend.models import (
    User,
    Department,
    Document,
    DocumentDepartmentAccess
)

from backend.rag.permissions import (
    apply_document_access_filter,
    can_access_document
)

def create_test_database():

    engine = create_engine(
        "sqlite://",

        connect_args={
            "check_same_thread": False
        },

        poolclass=StaticPool
    )

    Base.metadata.create_all(
        bind=engine
    )

    TestingSession = sessionmaker(
        bind=engine
    )

    return engine, TestingSession()

def test_department_document_permissions():

    engine, db = create_test_database()

    try:

        # 1. Create departments.
        hr = Department(
            name="Human Resources",
            code="HR"
        )

        finance = Department(
            name="Finance",
            code="FIN"
        )

        db.add_all([hr, finance])
        db.flush()

        # 2. Create users.
        admin = User(
            full_name="Administrator",
            email="admin@test.com",
            hashed_password="test_hash",
            role="admin",
            is_active=True
        )

        hr_employee = User(
            full_name="HR Employee",
            email="hr@test.com",
            hashed_password="test_hash",
            role="employee",
            department_id=hr.id,
            is_active=True
        )

        finance_employee = User(
            full_name="Finance Employee",
            email="finance@test.com",
            hashed_password="test_hash",
            role="employee",
            department_id=finance.id,
            is_active=True
        )

        unassigned_employee = User(
            full_name="Unassigned Employee",
            email="unassigned@test.com",
            hashed_password="test_hash",
            role="employee",
            is_active=True
        )

        db.add_all([
            admin,
            hr_employee,
            finance_employee,
            unassigned_employee
        ])

        db.flush()

        # 3. Create documents.
        company_document = Document(
            original_filename="Company_Handbook.pdf",
            stored_filename="handbook.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=1000,
            status="ready",
            visibility="all_employees",
            uploaded_by=admin.id
        )

        hr_document = Document(
            original_filename="HR_Policy.pdf",
            stored_filename="hr_policy.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=1000,
            status="ready",
            visibility="selected_departments",
            uploaded_by=admin.id
        )

        finance_document = Document(
            original_filename="Finance_Report.pdf",
            stored_filename="finance.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=1000,
            status="ready",
            visibility="selected_departments",
            uploaded_by=admin.id
        )

        admin_document = Document(
            original_filename="Executive_Policy.pdf",
            stored_filename="executive.pdf",
            file_type="pdf",
            mime_type="application/pdf",
            file_size_bytes=1000,
            status="ready",
            visibility="admin_only",
            uploaded_by=admin.id
        )

        db.add_all([
            company_document,
            hr_document,
            finance_document,
            admin_document
        ])

        db.flush()

        # 4. Assign departments to restricted documents.
        db.add_all([
            DocumentDepartmentAccess(
                document_id=hr_document.id,
                department_id=hr.id
            ),

            DocumentDepartmentAccess(
                document_id=finance_document.id,
                department_id=finance.id
            )
        ])

        db.commit()

        # 5. Test HR employee access.
        hr_access = apply_document_access_filter(
            db.query(Document),
            hr_employee
        ).all()

        hr_names = {
            doc.original_filename
            for doc in hr_access
        }

        assert "Company_Handbook.pdf" in hr_names
        assert "HR_Policy.pdf" in hr_names
        assert "Finance_Report.pdf" not in hr_names
        assert "Executive_Policy.pdf" not in hr_names

        # 6. Test Finance employee access.
        finance_access = apply_document_access_filter(
            db.query(Document),
            finance_employee
        ).all()

        finance_names = {
            doc.original_filename
            for doc in finance_access
        }

        assert "Company_Handbook.pdf" in finance_names
        assert "Finance_Report.pdf" in finance_names
        assert "HR_Policy.pdf" not in finance_names
        assert "Executive_Policy.pdf" not in finance_names

        # 7. Test an employee without a department.
        unassigned_access = apply_document_access_filter(
            db.query(Document),
            unassigned_employee
        ).all()

        unassigned_names = {
            doc.original_filename
            for doc in unassigned_access
        }

        assert unassigned_names == {
            "Company_Handbook.pdf"
        }

        # 8. Test administrator access.
        admin_access = apply_document_access_filter(
            db.query(Document),
            admin
        ).all()

        assert len(admin_access) == 4

        # 9. Test the individual access checker.
        assert can_access_document(
            hr_document,
            hr_employee,
            db
        ) is True

        assert can_access_document(
            finance_document,
            hr_employee,
            db
        ) is False

        assert can_access_document(
            admin_document,
            hr_employee,
            db
        ) is False

        assert can_access_document(
            admin_document,
            admin,
            db
        ) is True

    finally:

        db.close()
        engine.dispose()