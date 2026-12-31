"""Назначение агента-исполнителя по персональному токену (спека 041, ADR-0036)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import exists, literal, or_, select

from app.core.clock import utcnow
from app.core.errors import ErrorCode, NotFound, Unprocessable
from app.core.pagination import PageParams, paginate
from app.domain.access.policy import TaskFacts, can_change_task_status
from app.domain.access.roles import Actor, Role
from app.domain.comments import service as comments
from app.domain.events.catalog import EventAction
from app.domain.events.writer import record_event
from app.domain.projects.models import Project, ProjectMember
from app.domain.tasks import positions
from app.domain.tasks.context import load_task_context
from app.domain.tasks.models import Task, TaskStatus
from app.domain.tokens.models import ApiToken

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class AgentRef:
    id: UUID
    name: str
    stale: bool
    claimed: bool


@dataclass(frozen=True)
class AgentTaskItem:
    id: UUID
    title: str
    description: str


@dataclass(frozen=True)
class AgentTaskCard:
    id: UUID
    status: TaskStatus


def _invalid(message: str) -> Unprocessable:
    return Unprocessable(message, code=ErrorCode.validation_error)


def _is_stale(tok: ApiToken, now: datetime) -> bool:
    return tok.revoked_at is not None or tok.expires_at <= now or tok.read_only


async def agent_ref(db: AsyncSession, task: Task) -> AgentRef | None:
    """Снимок назначения для карточки; отозванный/истёкший/read-only — ``stale``."""
    if task.agent_token_id is None:
        return None
    tok = (
        await db.execute(select(ApiToken).where(ApiToken.id == task.agent_token_id))
    ).scalar_one_or_none()
    if tok is None:
        return None
    return AgentRef(
        id=tok.id,
        name=tok.name,
        stale=_is_stale(tok, utcnow()),
        claimed=task.agent_claimed_at is not None,
    )


async def apply_agent(db: AsyncSession, actor: Actor, task: Task, token_id: UUID | None) -> None:
    """Пишет ``agent_token_id`` на уже заблокированной строке; новое назначение сбрасывает claim."""
    if token_id is None:
        task.agent_token_id = None
        task.agent_claimed_at = None
        return
    tok = (
        await db.execute(
            select(ApiToken).where(
                ApiToken.id == token_id,
                ApiToken.user_id == actor.user_id,
                ApiToken.workspace_id == actor.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if tok is None or _is_stale(tok, utcnow()):
        raise _invalid("Назначить можно только свой активный токен без ограничения на чтение")
    if task.agent_token_id != token_id:
        task.agent_token_id = token_id
        task.agent_claimed_at = None


async def resolve_pat(db: AsyncSession, token_id: UUID | None) -> UUID | None:
    """Id PAT, если строка ``api_token`` жива; OAuth и чужой id — ``None``."""
    if token_id is None:
        return None
    found = (
        await db.execute(
            select(ApiToken.id).where(
                ApiToken.id == token_id,
                ApiToken.revoked_at.is_(None),
                ApiToken.expires_at > utcnow(),
            )
        )
    ).scalar_one_or_none()
    return found


async def list_agent_tasks(
    db: AsyncSession, actor: Actor, params: PageParams, token_id: UUID | None
) -> tuple[list[AgentTaskItem], bool]:
    token_id = await resolve_pat(db, token_id)
    if token_id is None:
        return [], False
    stmt = (
        select(Task)
        .join(Project, Project.id == Task.project_id)
        .where(
            Project.workspace_id == actor.workspace_id,
            Project.deleted_at.is_(None),
            or_(
                Project.owner_id == actor.user_id,
                exists().where(
                    ProjectMember.project_id == Project.id,
                    ProjectMember.user_id == actor.user_id,
                ),
            ),
            or_(
                literal(actor.role == Role.BUSINESS_ADMIN),
                Project.owner_id == actor.user_id,
                Task.assignee_id == actor.user_id,
            ),
            Task.workspace_id == actor.workspace_id,
            Task.agent_token_id == token_id,
            Task.deleted_at.is_(None),
            Task.status.in_((TaskStatus.TODO.value, TaskStatus.IN_PROGRESS.value)),
        )
        .order_by(Task.agent_claimed_at.asc().nulls_first(), Task.created_at, Task.id)
    )
    tasks, has_next = await paginate(db, stmt, params)
    return [
        AgentTaskItem(id=task.id, title=task.title, description=task.description) for task in tasks
    ], has_next


async def _lock_task(db: AsyncSession, task_id: UUID) -> Task:
    task = (
        await db.execute(
            select(Task)
            .where(Task.id == task_id, Task.deleted_at.is_(None))
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if task is None:
        raise NotFound("Задача не найдена")
    return task


async def _assigned(db: AsyncSession, actor: Actor, task_id: UUID, token_id: UUID) -> Task:
    ctx = await load_task_context(db, actor, task_id, lock_project="share")
    task = await _lock_task(db, task_id)
    facts = TaskFacts(task.created_by, task.assignee_id, task.parent_id)
    if not can_change_task_status(actor, ctx.project, facts):
        raise NotFound("Задача не найдена")
    if task.workspace_id != actor.workspace_id or task.agent_token_id != token_id:
        raise NotFound("Задача не найдена")
    return task


async def _require_pat(db: AsyncSession, token_id: UUID | None) -> UUID:
    found = await resolve_pat(db, token_id)
    if found is None:
        raise NotFound("Задача не найдена")
    return found


async def _set_status(db: AsyncSession, actor: Actor, task: Task, status: TaskStatus) -> None:
    before = task.status
    if before == status.value:
        return
    if task.parent_id is None:
        await positions.move_task(db, task, status=status, before_task_id=None, after_task_id=None)
    else:
        task.status = status.value
    await db.flush()
    await record_event(
        db,
        workspace_id=actor.workspace_id,
        actor_id=actor.user_id,
        action=EventAction.TASK_UPDATED,
        entity_id=task.id,
        project_id=task.project_id,
        changed_fields=["status"],
        changes=[{"field": "status", "old": before, "new": status.value}],
    )


async def claim_agent_task(
    db: AsyncSession, actor: Actor, task_id: UUID, token_id: UUID | None
) -> AgentTaskCard:
    token_id = await _require_pat(db, token_id)
    peek = (
        await db.execute(
            select(Task).where(
                Task.id == task_id,
                Task.deleted_at.is_(None),
                Task.workspace_id == actor.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if peek is None or peek.agent_token_id != token_id:
        raise NotFound("Задача не найдена")
    if peek.parent_id is None and peek.status == TaskStatus.TODO.value:
        await positions.lock_task_columns(db, peek, TaskStatus.IN_PROGRESS)
    task = await _assigned(db, actor, task_id, token_id)
    if task.status not in (TaskStatus.TODO.value, TaskStatus.IN_PROGRESS.value):
        raise NotFound("Задача не найдена")
    if task.agent_claimed_at is None:
        task.agent_claimed_at = utcnow()
    if task.status == TaskStatus.TODO.value:
        await _set_status(db, actor, task, TaskStatus.IN_PROGRESS)
    await db.flush()
    return AgentTaskCard(id=task.id, status=TaskStatus(task.status))


async def submit_agent_result(
    db: AsyncSession, actor: Actor, task_id: UUID, result: str, token_id: UUID | None
) -> AgentTaskCard:
    token_id = await _require_pat(db, token_id)
    peek = (
        await db.execute(
            select(Task).where(
                Task.id == task_id,
                Task.deleted_at.is_(None),
                Task.workspace_id == actor.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if peek is None or peek.agent_token_id != token_id:
        raise NotFound("Задача не найдена")
    if peek.parent_id is None and peek.status != TaskStatus.REVIEW.value:
        await positions.lock_task_columns(db, peek, TaskStatus.REVIEW)
    task = await _assigned(db, actor, task_id, token_id)
    if task.agent_claimed_at is None:
        raise _invalid("Сначала возьмите задачу")
    if task.status == TaskStatus.REVIEW.value:
        return AgentTaskCard(id=task.id, status=TaskStatus.REVIEW)
    if task.status != TaskStatus.IN_PROGRESS.value:
        raise _invalid("Задача уже не в работе")
    await comments.create_comment(db, actor, task.id, result)
    await _set_status(db, actor, task, TaskStatus.REVIEW)
    await db.flush()
    return AgentTaskCard(id=task.id, status=TaskStatus.REVIEW)
