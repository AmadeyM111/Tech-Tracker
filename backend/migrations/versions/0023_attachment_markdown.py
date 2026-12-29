"""Вложения Markdown: kind md в CHECK (спека 040, ADR-0035).

Цепочка: … → 0022 → 0023. ``down_revision=0022``.
Downgrade возвращает прежний CHECK (строки ``kind='md'`` тогда мешают откату).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_attachment_kind_valid"
_KINDS_011 = "kind IN ('pdf','docx','xlsx','pptx','txt','csv','png','jpeg','gif','webp')"
_KINDS_040 = "kind IN ('pdf','docx','xlsx','pptx','txt','csv','png','jpeg','gif','webp','md')"


def upgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "attachment", type_="check")
    op.create_check_constraint(op.f(_CHECK), "attachment", _KINDS_040)


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "attachment", type_="check")
    op.create_check_constraint(op.f(_CHECK), "attachment", _KINDS_011)
