# Tasks: 039

Общие условия: `TEST_DATABASE_URL` оканчивается на `_test`. Файлы задачи — ниже.

## T01 Контракт
Спека, ADR-0034, REGISTRY, миграция 0022, OpenAPI, каталог событий.

Файлы: `specs/039-project-invite/*`, `docs/adr/0034-project-invite.md`, `docs/adr/REGISTRY.md`,
`docs/backlog.md`, `docs/data-model.md`, `docs/api/openapi.json`,
`backend/migrations/versions/0022_project_invite.py`, `backend/app/domain/projects/models.py`,
`backend/app/domain/events/catalog.py`, `backend/tests/unit/test_event_catalog.py`,
`backend/tests/upgrade002_support.py`, `backend/tests/db/test_migrations.py`,
`backend/tests/db/test_007_schema.py`, `backend/tests/db/test_019_schema.py`,
`backend/tests/cli/test_openapi.py`, `frontend/src/shared/api/schema.d.ts`.

## T02 Домен и API
`invites.py`, маршруты, тесты AC-1…AC-7.

Файлы: `backend/app/domain/projects/invites.py`, `backend/app/api/v1/invites.py`,
`backend/app/api/v1/projects.py`, `backend/app/api/v1/__init__.py`,
`backend/app/api/v1/schemas/projects.py`, `backend/tests/api/test_039_project_invite.py`,
`backend/tests/api/test_route_guards.py`, `backend/tests/db/test_039_schema.py`.

## T03 UI
`InviteLink`, `InvitePage`, `inviteStorage`, строки `ru.ts`, vitest.

Файлы: `frontend/src/features/projects/InviteLink.tsx`,
`frontend/src/features/projects/InvitePage.tsx`, `frontend/src/features/projects/inviteStorage.ts`,
`frontend/src/features/projects/api.ts`, `frontend/src/features/projects/ProjectPage.tsx`,
`frontend/src/features/projects/members.css`, `frontend/src/app/router.tsx`,
`frontend/src/shared/i18n/ru.ts`, `frontend/tests/features/projects/InviteLink.test.tsx`,
`frontend/tests/features/projects/InvitePage.test.tsx`,
`frontend/tests/features/projects/inviteStorage.test.ts`,
`frontend/tests/features/projects/helpers.tsx`,
`frontend/tests/features/projects/MemberAdd.test.tsx`,
`backend/tests/infra/test_frontend_scaffold.py`.
