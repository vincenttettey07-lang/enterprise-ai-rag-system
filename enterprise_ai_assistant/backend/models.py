from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text
)


from sqlalchemy import JSON
from sqlalchemy import Index, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(120),
        unique=True,
        nullable=False
    )

    # Example: HR, FINANCE, IT
    code: Mapped[str] = mapped_column(
        String(30),
        unique=True,
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(
        "role IN ('admin', 'employee')",

        name = "check_user_role"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index = True
    )

    full_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False
    )


    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False
    )

    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(20),
        default="employee",
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default= True,
        nullable = False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=True,
        index=True
    )

    custom_role_id: Mapped[int | None] = mapped_column(
        ForeignKey("custom_roles.id", ondelete="RESTRICT"),
        nullable=True,
        index=True
    )


class UserInvitation(Base):
    __tablename__ = "user_invitations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    invited_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=True,
    )
    custom_role_id: Mapped[int | None] = mapped_column(
        ForeignKey("custom_roles.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (
        Index(
            "ix_login_attempts_identifier_created_at",
            "identifier_hash",
            "created_at",
        ),
        Index("ix_login_attempts_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    identifier_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class LoginRateLimitLock(Base):
    __tablename__ = "login_rate_limit_locks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)


class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class CustomRole(Base):
    __tablename__ = "custom_roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_system_role: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class RolePermission(Base):
    __tablename__ = "role_permissions"

    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="unique_role_permission"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    role_id: Mapped[int] = mapped_column(
        ForeignKey("custom_roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    permission_id: Mapped[int] = mapped_column(
        ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False, index=True
    )

class Document(Base):
    __tablename__ = "documents"

    __table_args__ = (
            CheckConstraint(
                "status IN ('uploaded', 'processing', 'ready', 'failed')",
                name="check_document_status"
            ),
            CheckConstraint(
                """
                visibility IN (
                    'all_employees',
                    'admin_only',
                    'selected_departments',
                    'selected_roles',
                    'departments_and_roles'
                )
                """,
                name="check_document_visibility"
            ),
            CheckConstraint(
                "file_size_bytes > 0",
                name="check_document_file_size"
            ),
            Index(
                "uq_one_current_document_version",
                "document_group_id",
                unique=True,
                sqlite_where=text("is_current = 1 AND is_deleted = 0"),
            ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Original name supplied by the administrator
    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable= False
    )

    # Unique name generated by our application
    stored_filename: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )

    # Example: pdf, docx, txt, png, jpg
    file_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    # Example: application/pdf or image/png
    mime_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    file_size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="uploaded",
        nullable=False,
        index=True,
    )

    # Controls who can retreive information from this document
    visibility: Mapped[str] = mapped_column(
        String(30),
        default="all_employees",
        nullable=False
    )

    # Administrator who upload the file
    uploaded_by: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    document_group_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default=lambda: str(uuid.uuid4()),
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")


class DocumentContent(Base):
    __tablename__ = "document_contents"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"),
        nullable=False,
        index=True
    )

    # text, OCR, table, etc.
    content_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    content_text: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    # PDF page number, if available
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    source_label: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )


class DocumentAsset(Base):
    __tablename__ = "document_assets"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"),
        nullable=False,
        index=True
    )

    # Location of the extracted image in our storage
    stored_filename: Mapped[str] = mapped_column(
        String(500),
        unique=True,
        nullable=False
    )

    mime_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    # Text recognized inside the image
    ocr_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # To be populated later by our vision model
    visual_description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="unique_document_chunk"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Original document
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"),
        nullable=False,
        index=True
    )

    # Links back to the extracted text, when applicable
    source_content_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_contents.id"),
        nullable=True
    )

    # Links back to an image description, when applicable
    source_asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_assets.id"),
        nullable=True
    )

    # Position of the chunk inside its document
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    # text, image_ocr or image_description
    content_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    # Actual text that will later be embedded
    chunk_text: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    # Source information for citations
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    source_label: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    char_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Each conversation belongs to one user.
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    title: Mapped[str] = mapped_column(
        String(200),
        default="New conversation",
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )

class ConversationMessage(Base):
    __tablename__ = "conversation_messages"

    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="check_conversation_message_role"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"),
        nullable=False,
        index=True
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    # Stores source citations returned by the AI.
    sources: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

class ModelUsage(Base):
    __tablename__ = "model_usage"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    request_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    model: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    # Examples: chat_answer, image_description,
    # query_rewriting, answer_evaluation
    operation: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True
    )

    input_tokens: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    output_tokens: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    total_tokens: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    cached_input_tokens: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    reasoning_tokens: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    duration_ms: Mapped[float | None] = mapped_column(
        nullable=True
    )

    provider_request_id: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="success",
        nullable=False
    )

    error_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True
    )

class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nullable because some events happen before
    # a user has successfully authenticated.
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    request_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True
    )

    # Examples: auth.login_success, document.uploaded
    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True
    )

    resource_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    resource_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    outcome: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    # Only non-sensitive metadata belongs here.
    details: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True
    )

class BackgroundJob(Base):
    __tablename__ = "background_jobs"

    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="check_background_job_status"
        ),

        CheckConstraint(
            "progress >= 0 AND progress <= 100",
            name="check_background_job_progress"
        ),

        CheckConstraint(
            "attempts >= 0",
            name="check_background_job_attempts"
        )
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    # Example: document.ingest
    job_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    # Small structured data describing the job.
    # Never put document contents or secrets here.
    payload: Mapped[dict] = mapped_column(
        JSON,
        nullable=False
    )

    # General lifecycle state.
    status: Mapped[str] = mapped_column(
        String(20),
        default="queued",
        nullable=False,
        index=True
    )

    # Human-readable current processing stage.
    stage: Mapped[str] = mapped_column(
        String(100),
        default="queued",
        nullable=False
    )

    progress: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    # Retry management.
    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    max_attempts: Mapped[int] = mapped_column(
        Integer,
        default=3,
        nullable=False
    )

    # When a retry becomes eligible.
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    # Worker identification and recovery lease.
    locked_by: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Store a short, sanitized error description.
    last_error: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    resource_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    resource_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

class DocumentDepartmentAccess(Base):
    __tablename__ = "document_department_access"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "department_id",
            name="unique_document_department_access"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )


class DocumentRoleAccess(Base):
    __tablename__ = "document_role_access"

    __table_args__ = (
        UniqueConstraint("document_id", "role_id", name="unique_document_role_access"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[int] = mapped_column(
        ForeignKey("custom_roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )