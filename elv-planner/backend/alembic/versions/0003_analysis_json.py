"""Lưu kết quả phân tích gần nhất trên dự án (projects.analysis_json).

Revision ID: d4a9c1e7b2f3
Revises: c7d41e2a9f10
Create Date: 2026-11-20

Chỉ thêm cột nullable, không đổi dữ liệu cũ. Dự án cũ có analysis = null cho đến lần phân tích tiếp theo.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4a9c1e7b2f3"
down_revision: str | None = "c7d41e2a9f10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "analysis_json",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_column("analysis_json")
