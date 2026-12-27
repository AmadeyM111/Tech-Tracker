"""Публичный просмотр и принятие ссылки-приглашения (спека 039 FR-3, FR-4)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_active_actor, require_capability
from app.api.openapi import error_responses
from app.api.v1.schemas.projects import InvitePreviewOut
from app.core.db import DbSession
from app.domain.access.roles import Actor, Capability
from app.domain.projects import invites

router = APIRouter(prefix="/invites", tags=["invites"])

CurrentActor = Annotated[Actor, Depends(get_active_actor)]


@router.get(
    "/{token}",
    response_model=InvitePreviewOut,
    responses=error_responses(404, 422),
)
async def preview_invite(token: str, db: DbSession) -> InvitePreviewOut:
    """Без входа: название проекта по действующему токену; иначе 404 ``not_found``."""
    preview = await invites.preview_invite(db, token)
    return InvitePreviewOut(
        project_id=preview.project_id,
        project_name=preview.project_name,
        expires_at=preview.expires_at,
    )


@router.post(
    "/{token}/accept",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_capability(Capability.BUSINESS_ACCESS))],
    responses=error_responses(401, 403, 404, 422),
)
async def accept_invite(token: str, db: DbSession, actor: CurrentActor) -> Response:
    """Добавляет текущего пользователя в проект ссылки; уже участник — 204."""
    await invites.accept_invite(db, actor, token)
    return Response(status_code=204)
