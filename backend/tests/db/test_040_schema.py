"""Спека 040: CHECK kind допускает md, миграция 0023."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from sqlalchemy import text

from tests.db_support import run_alembic


@pytest.mark.committed
async def test_040_migration_0023_upgrade_downgrade_upgrade_and_check(
    committed: Any, test_database_url: str
) -> None:
    async def alembic(*args: str) -> None:
        result = await asyncio.to_thread(run_alembic, test_database_url, *args)
        assert result.returncode == 0, (
            f"alembic {' '.join(args)} rc={result.returncode}\n{result.stdout}\n{result.stderr}"
        )

    await alembic("upgrade", "head")
    await alembic("downgrade", "0022")
    await alembic("upgrade", "head")
    await alembic("check")


@pytest.mark.committed
async def test_040_kind_check_includes_md(committed: Any) -> None:
    async with committed() as session:
        allowed = (
            await session.execute(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conname = 'ck_attachment_kind_valid'"
                )
            )
        ).scalar_one()
    assert "'md'" in allowed
