"""Агент-исполнитель: agent_token_id и agent_claimed_at на task (спека 041, ADR-0036).

Цепочка: … → 0023 → 0024. ``down_revision=0023``.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("task", sa.Column("agent_token_id", sa.Uuid(), nullable=True))
    op.add_column("task", sa.Column("agent_claimed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        op.f("fk_task_agent_token_id_api_token"),
        "task",
        "api_token",
        ["agent_token_id"],
        ["id"],
        ondelete="SET NULL",
        deferrable=True,
        initially="IMMEDIATE",
    )
    op.create_check_constraint(
        "agent_claimed_fields",
        "task",
        "agent_claimed_at IS NULL OR agent_token_id IS NOT NULL",
    )
    op.create_index(
        "ix_task_workspace_id_agent_token_id",
        "task",
        ["workspace_id", "agent_token_id"],
        postgresql_where=sa.text("deleted_at IS NULL AND agent_token_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_task_workspace_id_agent_token_id", table_name="task")
    op.drop_constraint(op.f("ck_task_agent_claimed_fields"), "task", type_="check")
    op.drop_constraint(op.f("fk_task_agent_token_id_api_token"), "task", type_="foreignkey")
    op.drop_column("task", "agent_claimed_at")
    op.drop_column("task", "agent_token_id")
