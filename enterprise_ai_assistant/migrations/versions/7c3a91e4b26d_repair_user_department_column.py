"""repair missing user department assignment column

Revision ID: 7c3a91e4b26d
Revises: 2f4c8d9e1a6b
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7c3a91e4b26d"
down_revision: Union[str, Sequence[str], None] = "2f4c8d9e1a6b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("users") or not inspector.has_table("departments"):
        raise RuntimeError(
            "The users and departments tables must exist before repairing "
            "the user department column."
        )

    user_columns = {
        column["name"] for column in inspector.get_columns("users")
    }
    user_indexes = {
        index["name"] for index in inspector.get_indexes("users")
    }
    user_foreign_keys = {
        foreign_key.get("name")
        for foreign_key in inspector.get_foreign_keys("users")
    }

    has_department_id = "department_id" in user_columns
    has_department_index = "ix_users_department_id" in user_indexes
    has_department_foreign_key = (
        "fk_users_department_id_departments" in user_foreign_keys
    )
    if (
        has_department_id
        and has_department_index
        and has_department_foreign_key
    ):
        return

    with op.batch_alter_table("users") as batch_op:
        if not has_department_id:
            batch_op.add_column(
                sa.Column("department_id", sa.Integer(), nullable=True)
            )
        if not has_department_index:
            batch_op.create_index(
                "ix_users_department_id",
                ["department_id"],
                unique=False,
            )
        if not has_department_foreign_key:
            batch_op.create_foreign_key(
                "fk_users_department_id_departments",
                "departments",
                ["department_id"],
                ["id"],
                ondelete="RESTRICT",
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("users"):
        return

    user_columns = {
        column["name"] for column in inspector.get_columns("users")
    }
    user_indexes = {
        index["name"] for index in inspector.get_indexes("users")
    }
    user_foreign_keys = {
        foreign_key.get("name")
        for foreign_key in inspector.get_foreign_keys("users")
    }
    if "department_id" not in user_columns:
        return

    with op.batch_alter_table("users") as batch_op:
        if "fk_users_department_id_departments" in user_foreign_keys:
            batch_op.drop_constraint(
                "fk_users_department_id_departments",
                type_="foreignkey",
            )
        if "ix_users_department_id" in user_indexes:
            batch_op.drop_index("ix_users_department_id")
        batch_op.drop_column("department_id")
