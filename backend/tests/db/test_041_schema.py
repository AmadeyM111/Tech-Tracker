"""Спека 041: колонки агента на task, миграция 0024."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from sqlalchemy import text

from tests.db_support import run_alembic


@pytest.mark.committed
async def test_041_migration_0024_upgrade_downgrade_upgrade_and_check(
    committed: Any, test_database_url: str
) -> None:
    async def alembic(*args: str) -> None:
        result = await asyncio.to_thread(run_alembic, test_database_url, *args)
        assert result.returncode == 0, (
            f"alembic {' '.join(args)} rc={result.returncode}\n{result.stdout}\n{result.stderr}"
        )

    await alembic("upgrade", "head")
    await alembic("downgrade", "0023")
    await alembic("upgrade", "head")
    await alembic("check")


@pytest.mark.committed
async def test_041_task_agent_columns_and_check(committed: Any) -> None:
    async with committed() as session:
        cols = {
            row[0]
            for row in (
                await session.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'task' AND column_name IN "
                        "('agent_token_id', 'agent_claimed_at')"
                    )
                )
            ).all()
        }
        check = (
            await session.execute(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conname = 'ck_task_agent_claimed_fields'"
                )
            )
        ).scalar_one()
        fk = (
            await session.execute(
                text(
                    "SELECT confdeltype FROM pg_constraint "
                    "WHERE conname = 'fk_task_agent_token_id_api_token'"
                )
            )
        ).scalar_one()
    assert cols == {"agent_token_id", "agent_claimed_at"}
    assert "agent_claimed_at" in check
    assert "agent_token_id" in check
    assert fk in ("n", b"n")  # SET NULL
