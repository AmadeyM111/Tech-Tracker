# Plan: 039 ссылка-приглашение в проект

## Архитектура
- Таблица `project_invite`: PK `project_id` (одна строка на проект), `token_hash` UNIQUE 32 байта,
  `expires_at`, `revoked_at`, workspace/authored/timestamps как у соседних сущностей.
- Домен `app.domain.projects.invites`: статус, создать/заменить, отозвать, preview, accept.
  Accept вставляет `project_member` и пишет `member.added`; не вызывает `add_member` (там право
  управляющего).
- REST: три маршрута на `/projects/{id}/invite` (гейты проекта) и два публичных на `/invites/{token}`.
- UI: `InviteLink` на вкладке участников; страница `InvitePage` без GuestOnly.

## Решения
- Срок 7 суток, замена инвалидирует предыдущий токен.
- Возврат после входа: `sessionStorage`, не query `next`.
- События `invite.created` / `invite.revoked` только аудит.

## Зависимости
Новых библиотек нет. Миграция 0022 от головы `0020`.
