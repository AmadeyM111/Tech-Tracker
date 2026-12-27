"""Ссылка-приглашение в проект (спека 039). Не вызывает ``commit()``."""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.clock import utcnow
from app.core.errors import ErrorCode, Forbidden, NotFound, Unprocessable
from app.domain.access.policy import can_manage_members, can_view_project
from app.domain.access.recipients import RecipientPurpose, check_recipient
from app.domain.access.roles import Actor
from app.domain.events.catalog import EventAction
from app.domain.events.writer import record_event
from app.domain.projects.members import MAX_MEMBERS
from app.domain.projects.models import Project, ProjectInvite, ProjectMember
from app.domain.projects.queries import load_project_facts
from app.domain.users.directory import load_recipient

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

TTL = timedelta(days=7)
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("ascii")).digest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _parse_token(token: str) -> bytes:
    if _TOKEN_RE.fullmatch(token) is None:
        raise NotFound()
    return hash_token(token)


@dataclass(frozen=True)
class InviteStatus:
    active: bool
    expires_at: datetime | None


@dataclass(frozen=True)
class InviteCreated:
    token: str
    expires_at: datetime


@dataclass(frozen=True)
class InvitePreview:
    project_id: UUID
    project_name: str
    expires_at: datetime


def _is_active(row: ProjectInvite, now: datetime) -> bool:
    return row.revoked_at is None and row.expires_at > now


async def get_status(db: AsyncSession, actor: Actor, project_id: UUID) -> InviteStatus:
    facts = await load_project_facts(db, actor, project_id)
    if not can_view_project(actor, facts):
        raise NotFound()
    if not can_manage_members(actor, facts):
        raise Forbidden()
    row = await db.get(ProjectInvite, project_id)
    now = utcnow()
    if row is None or not _is_active(row, now):
        return InviteStatus(active=False, expires_at=None)
    return InviteStatus(active=True, expires_at=row.expires_at)


async def create_invite(db: AsyncSession, actor: Actor, project_id: UUID) -> InviteCreated:
    facts = await load_project_facts(db, actor, project_id, lock="update")
    if not can_view_project(actor, facts):
        raise NotFound()
    if not can_manage_members(actor, facts):
        raise Forbidden()
    token = new_token()
    now = utcnow()
    expires_at = now + TTL
    await db.execute(
        pg_insert(ProjectInvite)
        .values(
            project_id=project_id,
            workspace_id=actor.workspace_id,
            token_hash=hash_token(token),
            expires_at=expires_at,
            revoked_at=None,
            created_by=actor.user_id,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=["project_id"],
            set_={
                "token_hash": hash_token(token),
                "expires_at": expires_at,
                "revoked_at": None,
                "created_by": actor.user_id,
                "created_at": now,
                "updated_at": now,
            },
        )
    )
    await record_event(
        db,
        workspace_id=actor.workspace_id,
        actor_id=actor.user_id,
        action=EventAction.INVITE_CREATED,
        entity_id=project_id,
        project_id=project_id,
    )
    return InviteCreated(token=token, expires_at=expires_at)


async def revoke_invite(db: AsyncSession, actor: Actor, project_id: UUID) -> None:
    facts = await load_project_facts(db, actor, project_id, lock="update")
    if not can_view_project(actor, facts):
        raise NotFound()
    if not can_manage_members(actor, facts):
        raise Forbidden()
    now = utcnow()
    row = await db.get(ProjectInvite, project_id)
    if row is None or not _is_active(row, now):
        return
    row.revoked_at = now
    row.updated_at = now
    await record_event(
        db,
        workspace_id=actor.workspace_id,
        actor_id=actor.user_id,
        action=EventAction.INVITE_REVOKED,
        entity_id=project_id,
        project_id=project_id,
    )


async def preview_invite(db: AsyncSession, token: str) -> InvitePreview:
    digest = _parse_token(token)
    now = utcnow()
    row = (
        await db.execute(
            select(ProjectInvite, Project.name)
            .join(Project, Project.id == ProjectInvite.project_id)
            .where(
                ProjectInvite.token_hash == digest,
                ProjectInvite.revoked_at.is_(None),
                ProjectInvite.expires_at > now,
                Project.deleted_at.is_(None),
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFound()
    invite, name = row
    return InvitePreview(
        project_id=invite.project_id, project_name=name, expires_at=invite.expires_at
    )


async def accept_invite(db: AsyncSession, actor: Actor, token: str) -> UUID:
    """Добавляет актора в проект ссылки. Возвращает ``project_id``."""
    digest = _parse_token(token)
    now = utcnow()
    loaded = (
        await db.execute(
            select(ProjectInvite, Project)
            .join(Project, Project.id == ProjectInvite.project_id)
            .where(
                ProjectInvite.token_hash == digest,
                ProjectInvite.revoked_at.is_(None),
                ProjectInvite.expires_at > now,
                Project.deleted_at.is_(None),
            )
            .with_for_update(of=ProjectInvite)
        )
    ).one_or_none()
    if loaded is None:
        raise NotFound()
    invite, project = loaded
    if invite.workspace_id != actor.workspace_id:
        raise NotFound()
    recipient = await load_recipient(db, actor.workspace_id, actor.user_id, lock=True)
    check_recipient(recipient, RecipientPurpose.PROJECT_MEMBER, project_member_ids=None)
    already = (
        actor.user_id == project.owner_id
        or (
            await db.execute(
                select(ProjectMember.user_id).where(
                    ProjectMember.project_id == project.id, ProjectMember.user_id == actor.user_id
                )
            )
        ).first()
        is not None
    )
    if already:
        return project.id
    count = await db.scalar(
        select(func.count())
        .select_from(ProjectMember)
        .where(ProjectMember.project_id == project.id)
    )
    if (count or 0) >= MAX_MEMBERS:
        raise Unprocessable(code=ErrorCode.limit_reached)
    inserted = await db.execute(
        pg_insert(ProjectMember)
        .values(
            project_id=project.id,
            user_id=actor.user_id,
            workspace_id=actor.workspace_id,
            created_by=actor.user_id,
        )
        .on_conflict_do_nothing(index_elements=["project_id", "user_id"])
    )
    if getattr(inserted, "rowcount", None) == 0:
        return project.id
    await record_event(
        db,
        workspace_id=actor.workspace_id,
        actor_id=actor.user_id,
        action=EventAction.MEMBER_ADDED,
        entity_id=actor.user_id,
        project_id=project.id,
    )
    return project.id
