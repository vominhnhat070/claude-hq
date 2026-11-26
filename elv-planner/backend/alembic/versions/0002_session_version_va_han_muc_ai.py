"""session_version cho thu hồi phiên; bảng ai_quota_daily cho hạn mức AI chống race.

Revision ID: c7d41e2a9f10
Revises: b1ff8f8d42fb
Create Date: 2026-11-20

Phiên cũ (token không có "sv") sẽ không còn hợp lệ sau migration này. Đây là chủ ý.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d41e2a9f10"
down_revision: str | None = "b1ff8f8d42fb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("session_version", sa.Integer(), server_default="1", nullable=False)
        )

    op.create_table(
        "ai_quota_daily",
        sa.Column("user_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("used", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "day"),
    )


def downgrade() -> None:
    op.drop_table("ai_quota_daily")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("session_version")
