from datetime import datetime
from typing import Literal
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator
)

class UserCreate(BaseModel):

    full_name: str = Field(
        min_length = 2,
        max_length = 120
    )

    email: EmailStr

    password: str = Field(
        min_length = 12,
        max_length = 128
    )

    @field_validator("email",mode = "before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        
        return value


class UserLogin(BaseModel):

    email: EmailStr

    password: str

class UserRead(BaseModel):

    id: int
    full_name: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime
    department_id: int | None = None


    model_config = ConfigDict(from_attributes=True)


class DocumentRead(BaseModel):
    id: int
    original_filename: str
    file_type: str
    mime_type: str
    file_size_bytes: int
    status: str
    visibility: str
    uploaded_by: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeSearchRequest(BaseModel):

    query: str = Field(
        min_length=2,
        max_length=2000
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=10
    )

    @field_validator("query")
    @classmethod
    def validate_query(cls, value):

        value = value.strip()

        if not value:
            raise ValueError(
                "Search query cannot be empty."
            )

        return value

class ChatRequest(BaseModel):

    message: str = Field(
        min_length=2,
        max_length=4000
    )

    conversation_id: int | None = None

    @field_validator("message")
    @classmethod
    def validate_message(cls, value):

        value = value.strip()

        if not value:
            raise ValueError(
                "Message cannot be empty."
            )

        return value

class ChatResponse(BaseModel):

    conversation_id: int

    answer: str

    sources: list[dict] = Field(
        default_factory=list
    )

class EmployeeInvitationCreate(BaseModel):
    full_name: str = Field(
        min_length=2,
        max_length=120
    )

    email: EmailStr

    department_id: int | None = None
    custom_role_id: int | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_invitation_email(cls, value):

        if isinstance(value, str):
            return value.strip().lower()

        return value


class EmployeeInvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class EmployeeInvitationCreated(BaseModel):
    id: int
    email: EmailStr
    expires_at: datetime
    token: str


class AdminUserUpdate(BaseModel):

    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=120
    )

    role: Literal["admin", "employee"] | None = None

    department_id: int | None = None
    custom_role_id: int | None = None

    is_active: bool | None = None

class AdminUserRead(BaseModel):

    id: int
    full_name: str
    email: EmailStr
    role: str
    department_id: int | None
    custom_role_id: int | None = None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )

class DepartmentCreate(BaseModel):

    name: str = Field(
        min_length=2,
        max_length=120
    )

    code: str = Field(
        min_length=2,
        max_length=30
    )

    description: str | None = Field(
        default=None,
        max_length=500
    )

    @field_validator("name")
    @classmethod
    def normalize_department_name(cls, value):
        return value.strip()

    @field_validator("code")
    @classmethod
    def normalize_department_code(cls, value):
        return value.strip().upper()

class DepartmentRead(BaseModel):

    id: int
    name: str
    code: str
    description: str | None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )

class DocumentPermissionsUpdate(BaseModel):

    visibility: Literal[
        "all_employees",
        "admin_only",
        "selected_departments",
        "selected_roles",
        "departments_and_roles"
    ]

    department_ids: list[int] = Field(
        default_factory=list
    )
    role_ids: list[int] = Field(default_factory=list)


class CustomRoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class CustomRoleRead(BaseModel):
    id: int
    name: str
    description: str | None
    is_active: bool
    is_system_role: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RolePermissionsUpdate(BaseModel):
    permission_codes: list[str] = Field(default_factory=list)