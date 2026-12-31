# Plan: агент-исполнитель на задаче

- **Spec:** ./spec.md (статус APPROVED)
- **Статус:** APPROVED

## 1. Подход
Колонки на `task`, не отдельная учётка. MCP читает `token_id` из контекста запроса.
REST пишет `agent_token_id` через PATCH карточки. Claim держит строку `FOR NO KEY UPDATE`.

## 2. Решения
| Решение | Выбрано | Отвергнутые альтернативы | Почему |
|---------|---------|--------------------------|--------|
| Кто агент | FK на `api_token` | `app_user.is_agent` | спека 022 запретила учётку в этом срезе |
| Очередь | фильтр по текущему PAT | общая очередь пространства | «только свой токен» |
| Сдача | комментарий + `review` | сразу `done` | `human_close_only` и проверка человеком |
| Право назначить | как смена статуса | только БА | исполнитель назначает своего Юрмунга |

## 3. Затрагиваемые модули и файлы
- `backend/migrations/versions/0024_agent_executors.py`
- `backend/app/domain/tasks/models.py`, `agents.py`, `service.py`, `queries.py`
- `backend/app/api/mcp/tools/agents.py`, `tasks.py` schemas, `events/catalog.py`
- `frontend` карточка задачи, `ru.ts`

## 4. Интерфейсы
```
list_agent_tasks({}) -> {items:[{id,title,description}], page, page_size, has_next}
claim_agent_task({task_id}) -> {id, status}
submit_agent_result({task_id, result}) -> {id, status}
PATCH /tasks/{id} {agent_token_id: uuid | null}
```

## 5. Данные и эксперименты (для ML)
Не применимо.

## 6. Тестовая стратегия и трассировка
| AC | Где реализуется | Тест |
|----|-----------------|------|
| AC-1,2,9 | REST PATCH | `test_041_agent_executors.py` |
| AC-3…8, AC-10, AC-11 | MCP | тот же файл |
| схема | alembic | `test_041_schema.py` |

## 7. Зависимости
Нет.

## 8. Риски
Autodeploy остановится на 0024. Оркестратор предупреждён спекой.
