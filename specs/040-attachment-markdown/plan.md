# Plan: Вложения Markdown (040)

- **Spec:** ./spec.md (APPROVED)
- **Статус:** APPROVED
- **ADR:** 0035

## 1. Подход
Добавляем `FileKind.MD` рядом с TXT/CSV: те же проверки текста, MIME `text/markdown`.
CHECK в БД расширяем миграцией 0023. Карточка не рендерит Markdown.

## 2. Решения
| Решение | Выбрано | Отвергнутые | Почему |
|---------|---------|-------------|--------|
| Расширение | только `.md` | `.markdown` | запрос владельца |
| Отдача | `attachment` | `inline` | не исполнять разметку в браузере |
| MIME | `text/markdown` | `text/plain` | RFC 7763; `nosniff` + disposition |

## 3. Затрагиваемые модули
- `backend/app/domain/attachments/types.py` — kind, расширение, текст, MIME
- `backend/app/domain/attachments/models.py` — CHECK
- `backend/migrations/versions/0023_attachment_markdown.py` — CHECK
- `frontend/src/features/attachments/Attachments.tsx`, `ru.ts`
- OpenAPI / `schema.d.ts` — enum `FileKind`

## 4. Интерфейсы
Без новых маршрутов. `AttachmentOut.kind` получает значение `md`.

## 5. Тестовая стратегия
| AC | Где |
|----|-----|
| AC-1, AC-2, AC-4 | `test_011_types.py`, `test_011_attachments.py` |
| AC-3 | существующий тест отдачи + кейс md |
| AC-5 | vitest `Attachments.test.tsx` |
| CHECK | `test_040_schema.py` |

## 6. Зависимости
Нет.

## 7. Риски
Autodeploy остановится на 0023. Выкатка с `ALLOW_MIGRATIONS=1`.
