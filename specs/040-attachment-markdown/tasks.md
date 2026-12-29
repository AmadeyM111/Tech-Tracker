# Tasks: Вложения Markdown (040)

Статусы: TODO | IN_PROGRESS | DONE | BLOCKED.

## T01 — контракт
- **Статус:** DONE
- **AC:** —
- **Файлы:** `specs/040-attachment-markdown/`, `docs/adr/0035-attachment-markdown.md`, `docs/adr/REGISTRY.md`, `docs/api/openapi.json`, `frontend/src/shared/api/schema.d.ts`
- **Описание:** спека, ADR, реестр, enum `md` в OpenAPI.
- **Готово, когда:** enum `FileKind` содержит `md`.

## T02 — приём и схема
- **Статус:** DONE
- **AC:** AC-1…AC-4
- **Файлы:** `backend/app/domain/attachments/types.py`, `models.py`, `0023_attachment_markdown.py`, тесты
- **Зависит от:** T01
- **Готово, когда:** pytest по типам, HTTP и схеме зелёный.

## T03 — карточка
- **Статус:** DONE
- **AC:** AC-5
- **Файлы:** `Attachments.tsx`, `ru.ts`, vitest
- **Зависит от:** T01
- **Готово, когда:** vitest Attachments зелёный.
