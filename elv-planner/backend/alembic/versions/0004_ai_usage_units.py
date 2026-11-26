"""Cột units cho ai_usage: số lượt AI thực tính cho mỗi lần phân tích (một lượt mỗi ô được model trả lời).

Revision ID: e5b2f8a6c9d1
Revises: d4a9c1e7b2f3
Create Date: 2026-11-20

Chỉ thêm cột có giá trị mặc định 1, dữ liệu cũ giữ nguyên (mỗi dòng cũ tương ứng một lượt).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5b2f8a6c9d1"
down_revision: str | None = "d4a9c1e7b2f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("ai_usage", schema=None) as batch_op:
        batch_op.add_column(sa.Column("units", sa.Integer(), server_default="1", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("ai_usage", schema=None) as batch_op:
        batch_op.drop_column("units")
