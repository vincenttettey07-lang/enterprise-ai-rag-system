"""add document lifecycle and RBAC

Revision ID: 2f4c8d9e1a6b
Revises: 9cb4a2984011
Create Date: 2026-11-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2f4c8d9e1a6b"
down_revision: Union[str, Sequence[str], None] = "9cb4a2984011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("permissions"):
        op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code"),
        )
    if not inspector.has_table("custom_roles"):
        op.create_table(
        "custom_roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_system_role", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name"),
        )
    inspector = sa.inspect(bind)
    if not inspector.has_table("role_permissions"):
        op.create_table(
        "role_permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["custom_roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("role_id", "permission_id", name="unique_role_permission"),
        )
    inspector = sa.inspect(bind)
    if not inspector.has_table("document_role_access"):
        op.create_table(
        "document_role_access",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["custom_roles.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("document_id", "role_id", name="unique_document_role_access"),
        )

    inspector = sa.inspect(bind)
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    if "custom_role_id" not in user_columns:
        with op.batch_alter_table("users", schema=None) as batch_op:
            batch_op.add_column(sa.Column("custom_role_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                "fk_users_custom_role_id",
                "custom_roles",
                ["custom_role_id"],
                ["id"],
                ondelete="RESTRICT",
            )
            batch_op.create_index("ix_users_custom_role_id", ["custom_role_id"], unique=False)

    documents_exist = sa.inspect(bind).has_table("documents")
    if documents_exist:
        op.execute("UPDATE documents SET status = 'uploaded' WHERE status = 'Uploaded'")

        with op.batch_alter_table("documents", schema=None) as batch_op:
            batch_op.add_column(sa.Column("document_group_id", sa.String(36), nullable=True))
            batch_op.add_column(sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"))
            batch_op.add_column(sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.text("1")))
            batch_op.add_column(sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("0")))
            batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
            batch_op.add_column(sa.Column("sha256_hash", sa.String(64), nullable=False, server_default=""))
            batch_op.create_index("ix_documents_document_group_id", ["document_group_id"], unique=False)

        op.execute(
            "UPDATE documents SET document_group_id = lower(hex(randomblob(16))) "
            "WHERE document_group_id IS NULL"
        )

        with op.batch_alter_table("documents", schema=None) as batch_op:
            batch_op.alter_column("document_group_id", existing_type=sa.String(36), nullable=False)
            batch_op.create_index(
                "uq_one_current_document_version",
                ["document_group_id"],
                unique=True,
                sqlite_where=sa.text("is_current = 1 AND is_deleted = 0"),
            )


def downgrade() -> None:
    with op.batch_alter_table("documents", schema=None) as batch_op:
        batch_op.drop_index("uq_one_current_document_version")
        batch_op.drop_index("ix_documents_document_group_id")
        batch_op.drop_column("sha256_hash")
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("is_deleted")
        batch_op.drop_column("is_current")
        batch_op.drop_column("version_number")
        batch_op.drop_column("document_group_id")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index("ix_users_custom_role_id")
        batch_op.drop_constraint("fk_users_custom_role_id", type_="foreignkey")
        batch_op.drop_column("custom_role_id")
    op.drop_table("document_role_access")
    op.drop_table("role_permissions")
    op.drop_table("custom_roles")
    op.drop_table("permissions")
