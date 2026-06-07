# Семейная ячейка — MVP-1

Бэкенд продукта «Семейная ячейка»: семьи, роли, чат, статусы безопасности (SOS),
in-app уведомления и аудит. Реализован как standalone-сервис на FastAPI.

Это НЕ мессенджер и НЕ суперапп. Сознательно НЕ входит в MVP-1: личные чаты, push,
in-app звонки (только `tel:`), ИИ, игра, оплата, архив, роль GUEST.

## Стек

- Python 3.11+
- FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2
- pytest + Starlette TestClient
- БД: SQLite (dev/тесты), совместимо с PostgreSQL

## Установка

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Конфигурация

Скопируйте `.env.example` в `.env` и при необходимости измените значения
(переменные имеют префикс `FAMILY_CELL_`).

## Миграции и запуск

```bash
# Применить миграции (создаст схему БД)
alembic upgrade head

# Запустить сервер разработки
uvicorn app.main:app --reload
```

Документация API доступна на `http://127.0.0.1:8000/docs`.

## Тесты

```bash
pytest
```

Тесты используют отдельную временную SQLite-БД и не требуют запущенного сервера.

## Базовый сценарий (через API)

1. `POST /auth/register` и `POST /auth/login` — получить Bearer-токен.
2. `POST /families` — создать семью (создатель становится OWNER).
3. `POST /families/{id}/invites` — выпустить приглашение (роль ADULT/CHILD/ELDER).
4. `POST /family-invites/{code}/accept` — другой пользователь принимает приглашение.
5. `POST /families/{id}/messages` — написать в семейный чат.
6. `POST /families/{id}/safety/sos` — отправить SOS (уведомления уйдут OWNER/ADULT).
7. `POST /safety-events/{id}/ack` / `/resolve` — обработать SOS (OWNER/ADULT).

## Архитектура

- Модули: `family_core`, `family_messaging`, `family_safety`, `family_notifications`,
  `family_audit` (в `app/modules`).
- Чат изолирован по `family_id` через `ChatAdapter`; на уровне БД это гарантирует
  составной внешний ключ `message(conversation_id, family_id) -> conversation(id, family_id)`.
- Realtime — интерфейс `RealtimeGateway` + реализация polling (WebSocket в MVP-1 нет).
- Уведомления — только in-app (`NotificationDispatcher`), push не реализуется.
- Права — deny by default, единая матрица в `app/permissions.py`.

Подробности — в `FAMILY_CELL_AUDIT.md` и `FAMILY_CELL_IMPLEMENTATION_REPORT.md`.
