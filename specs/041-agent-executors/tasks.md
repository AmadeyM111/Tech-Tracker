# Tasks: агент-исполнитель на задаче

Статусы: TODO | IN_PROGRESS | DONE.

## T01 — контракт
- **Статус:** DONE
- **AC:** —
- **Файлы:** `specs/041-agent-executors/*`, `docs/adr/0036-agent-executors.md`, `docs/adr/REGISTRY.md`
- **Зависит от:** —
- **Описание:** спека, план, ADR, номера миграции 0024.
- **Готово, когда:** файлы в первом коммите
- **Попытки:** 1

## T02 — модель и MCP
- **Статус:** IN_PROGRESS
- **AC:** AC-1…AC-9
- **Файлы:** `backend/app/domain/tasks/*`, `backend/app/api/mcp/tools/agents.py`, `backend/migrations/versions/0024_agent_executors.py`, `frontend/src/features/tasks/*`
- **Зависит от:** T01
- **Описание:** колонки, REST, три инструмента, карточка, тесты.
- **Готово, когда:** pytest и vitest по 041 зелёные
- **Попытки:** 1
