"""MCP-очередь агента-исполнителя: list / claim / submit (спека 041)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.mcp.context import current_request
from app.api.mcp.registry import ToolSpec
from app.api.mcp.tools.base import make_tool
from app.core.pagination import PageParams
from app.domain.access.roles import Actor, Capability
from app.domain.tasks import agents as agents_mod


class ListAgentTasksArgs(PageParams):
    model_config = ConfigDict(extra="forbid")


class ClaimAgentTaskArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID


class SubmitAgentResultArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    result: str = Field(min_length=1, max_length=10_000)


def _token_id() -> UUID | None:
    request = current_request()
    return None if request is None else request.principal.token_id


async def _list(db: AsyncSession, actor: Actor, args: ListAgentTasksArgs) -> dict[str, Any]:
    items, has_next = await agents_mod.list_agent_tasks(db, actor, args, _token_id())
    return {
        "items": [
            {"id": str(item.id), "title": item.title, "description": item.description}
            for item in items
        ],
        "page": args.page,
        "page_size": args.page_size,
        "has_next": has_next,
    }


async def _claim(db: AsyncSession, actor: Actor, args: ClaimAgentTaskArgs) -> dict[str, Any]:
    card = await agents_mod.claim_agent_task(db, actor, args.task_id, _token_id())
    return {"id": str(card.id), "status": card.status.value}


async def _submit(db: AsyncSession, actor: Actor, args: SubmitAgentResultArgs) -> dict[str, Any]:
    card = await agents_mod.submit_agent_result(db, actor, args.task_id, args.result, _token_id())
    return {"id": str(card.id), "status": card.status.value}


BA = Capability.BUSINESS_ACCESS


def agent_tools() -> list[ToolSpec]:
    return [
        make_tool(
            "list_agent_tasks",
            "Очередь задач текущего токена агента (todo и in_progress).",
            ListAgentTasksArgs,
            BA,
            _list,
        ),
        make_tool(
            "claim_agent_task",
            "Взять свою задачу: claim и при todo перевод в in_progress.",
            ClaimAgentTaskArgs,
            BA,
            _claim,
            write=True,
        ),
        make_tool(
            "submit_agent_result",
            "Сдать результат: комментарий и статус review. Только после claim.",
            SubmitAgentResultArgs,
            BA,
            _submit,
            write=True,
        ),
    ]
