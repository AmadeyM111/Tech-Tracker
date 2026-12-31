"""Схемы API задач (plan §11.4, D-51, D-52).

Входные схемы проверяют форму: длины, отсутствие NUL (PostgreSQL не принимает ``\\x00`` в
тексте), перечисления, строгий формат срока. «Название из одних пробелов» (D-52) проверяет
сервис. Все поля ответов обязательны; ``null`` — только там, где его разрешает plan §11.4.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.api.v1.schemas.common import ProjectRef, UserRef
from app.core.pagination import PageParams
from app.domain.tasks.models import DodKind, TaskMode, TaskPriority, TaskStatus
from app.domain.tasks.service import DESCRIPTION_MAX, TITLE_MAX

_NO_NUL = r"^[^\x00]*$"
_DUE_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _strict_iso_date(value: Any) -> Any:
    """D-51: только строка ``YYYY-MM-DD``; дата-время, число и т. п. — ошибка валидации."""
    if not isinstance(value, str) or _DUE_DATE_RE.fullmatch(value) is None:
        raise ValueError("Срок: дата в формате YYYY-MM-DD")
    return value  # календарную корректность («2026-02-30») проверяет разбор ``date``


TaskTitle = Annotated[str, Field(min_length=1, max_length=TITLE_MAX, pattern=_NO_NUL)]
TaskDescription = Annotated[str, Field(max_length=DESCRIPTION_MAX, pattern=_NO_NUL)]
DueDate = Annotated[
    date,
    BeforeValidator(_strict_iso_date),
    Field(json_schema_extra={"pattern": r"^\d{4}-\d{2}-\d{2}$"}),
]


class TaskListQuery(PageParams):
    """``?assignee_id&status&blocked&page&page_size`` списка задач проекта; фильтры — через «И»."""

    assignee_id: UUID | None = None
    status: TaskStatus | None = None
    blocked: bool | None = None


class DodCriterionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=500, pattern=_NO_NUL)
    required: bool = True
    kind: DodKind = DodKind.CHECKLIST


class TaskCreate(BaseModel):
    """Создание задачи и подзадачи; в схеме обязательно только ``title``.

    Задача верхнего уровня (``POST /projects/{id}/tasks``): обязательны ``description``
    (не пусто после обрезки пробелов; хранится как введено), ``due_date`` (не раньше сегодняшней
    даты по Europe/Moscow) и исполнитель. ``assignee_id`` не передан — исполнитель создатель;
    ``null`` — 422 ``validation_error`` («Пользователь» с ``null`` получает 403). Нет описания
    или срока, пустое описание — 422 ``validation_error``; срок в прошлом — 422
    ``due_date_in_past``. Права (403, 404) проверяются раньше полей.

    Подзадача (``POST /tasks/{id}/subtasks``): достаточно ``title``; описание и срок
    необязательны, срок в прошлом допустим. ``assignee_id`` не передан — «Пользователь»
    назначается сам, БА — без исполнителя; ``null`` — явно без исполнителя (различаются по
    ``model_fields_set``, FR-20).
    """

    model_config = ConfigDict(extra="forbid")

    title: TaskTitle
    description: TaskDescription = ""
    assignee_id: UUID | None = None
    due_date: DueDate | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    mode: TaskMode = TaskMode.ROUTINE
    dod_criteria: list[DodCriterionCreate] = Field(default_factory=list)


class TaskUpdate(BaseModel):
    """Все поля необязательны; не переданное поле не меняется (``model_fields_set``).

    ``null`` допустим только у ``assignee_id``, ``due_date`` и ``agent_token_id``
    (снимает значение). У остальных ``default_factory`` лишь делает поле
    необязательным без ``null``/``default`` в OpenAPI.

    Задача верхнего уровня (не подзадача): проверяются только реально меняющиеся поля.
    Снять исполнителя (``assignee_id: null``), снять срок (``due_date: null``) или сделать
    описание пустым (после обрезки пробелов) нельзя — 422 ``validation_error``; срок раньше
    сегодняшней даты по Europe/Moscow — 422 ``due_date_in_past`` (``validation_error``
    проверяется раньше). Неизменённые поля не проверяются: у задачи с пустым значением
    можно менять другие поля. Права (403, 404) проверяются раньше полей. У подзадачи
    снятие исполнителя и срока и срок в прошлом допустимы.
    """

    model_config = ConfigDict(extra="forbid")

    title: TaskTitle = Field(default_factory=str)
    description: TaskDescription = Field(default_factory=str)
    assignee_id: UUID | None = None
    due_date: DueDate | None = None
    priority: TaskPriority = Field(default_factory=lambda: TaskPriority.MEDIUM)
    status: TaskStatus = Field(default_factory=lambda: TaskStatus.TODO)
    blocked: bool = Field(default_factory=lambda: False)
    blocked_reason: str | None = None
    human_close_only: bool = Field(default_factory=lambda: True)
    agent_token_id: UUID | None = None


class DodCriterionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checked: bool
    evidence_ref: str | None = None
    evidence_note: str | None = None


class DodCriterionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    body: str
    required: bool
    checked: bool
    checked_by: UserRef | None
    checked_at: datetime | None
    position: int
    kind: DodKind
    evidence_ref: str | None
    evidence_note: str | None


class DodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    closed: int
    total: int
    human_close_only: bool
    items: list[DodCriterionOut]
    missing_artifacts: list[str]


class TaskPermissions(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    edit: bool
    change_status: bool
    change_assignee: bool
    delete: bool
    create_subtask: bool
    check_dod: bool
    change_agent: bool


class AgentRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    stale: bool
    claimed: bool


class TaskBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    status: TaskStatus
    priority: TaskPriority
    due_date: date | None
    assignee: UserRef | None


class TaskDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project: ProjectRef
    parent_id: UUID | None
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_date: date | None
    assignee: UserRef | None
    author: UserRef
    position: int | None
    subtasks: list[TaskBrief]
    progress: int | None
    created_at: datetime
    updated_at: datetime
    permissions: TaskPermissions
    last_client_name: str | None
    assignee_client_name: str | None
    blocked: bool
    blocked_reason: str | None
    blocked_by: UserRef | None
    blocked_at: datetime | None
    dod: DodOut
    mode: TaskMode
    source: str | None
    source_url: str | None
    agent: AgentRef | None


class TaskListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project: ProjectRef
    parent_id: UUID | None
    title: str
    status: TaskStatus
    priority: TaskPriority
    due_date: date | None
    assignee: UserRef | None
    created_at: datetime
    last_client_name: str | None
    assignee_client_name: str | None
    blocked: bool
