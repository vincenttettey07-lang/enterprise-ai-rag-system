"""add persistent login attempt rate limits

Revision ID: 1e6b9f4d2a80
Revises: 4a8f2d6c1b73
Create Date: 2026-12-07
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "1e6b9f4d2a80"
down_revision: Union[str, Sequence[str], None] = "4a8f2d6c1b73"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("identifier_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_login_attempts_identifier_created_at",
        "login_attempts",
        ["identifier_hash", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_login_attempts_created_at",
        "login_attempts",
        ["created_at"],
        unique=False,
    )
    op.create_table(
        "login_rate_limit_locks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.bulk_insert(
        sa.table(
            "login_rate_limit_locks",
            sa.column("id", sa.Integer()),
        ),
        [{"id": 1}],
    )


def downgrade() -> None:
    op.drop_table("login_rate_limit_locks")
    op.drop_index(
        "ix_login_attempts_created_at",
        table_name="login_attempts",
    )
    op.drop_index(
        "ix_login_attempts_identifier_created_at",
        table_name="login_attempts",
    )
    op.drop_table("login_attempts")
