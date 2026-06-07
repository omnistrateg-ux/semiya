# FAMILY_CELL_AUDIT.md

Аудит окружения и решение по реализации MVP-1 продукта «Семейная ячейка».

## 0. Резюме (TL;DR)

- Репозиторий `/Users/artempobedinskij/semiya` на момент старта **пустой**: ни кода, ни `.git`, ни существующего продукта.
- Переиспользовать нечего → **решение: STANDALONE (greenfield)**.
- Тем не менее архитектурные требования ТЗ выполнены через абстракции: чат за `ChatAdapter`, realtime за `RealtimeGateway` (polling), уведомления только in-app через `NotificationDispatcher`, единственная модель `User`.
- Терминал в окружении не выполняет команды (висит на старте). Поэтому код и тесты написаны файлами; установка зависимостей и запуск `pytest`/Alembic выполняются разработчиком вручную (инструкции в README и в отчёте).

## 1. Стек

Существующего стека нет. Выбран целевой стек (соответствует имеющимся в окружении skills/инструментам — FastAPI):

- Язык: Python 3.11+
- Web: FastAPI
- ORM: SQLAlchemy 2.0 (typed, `Mapped[...]`)
- Миграции: Alembic
- Валидация/схемы: Pydantic v2
- Тесты: pytest + Starlette `TestClient`
- БД: SQLite (dev/тесты), совместимо с PostgreSQL (prod). Всё время — timezone-aware UTC.

## 2. Auth / User

- Существующей auth-системы нет.
- Реализован **минимальный** auth-слой: `POST /auth/register`, `POST /auth/login` (JWT Bearer), зависимость `get_current_user`.
- **Единственная модель `User`** (`app/models/user.py`). Вторая модель пользователя не создаётся — все участники семьи ссылаются на этот `User` через `FamilyMember.user_id`.

## 3. Роли

- Существующей ролевой модели нет.
- Введены роли уровня семьи (enum `Role`): `OWNER`, `ADULT`, `CHILD`, `ELDER`. Роль `GUEST` не вводится (по ТЗ).
- Права — **deny by default**, единая матрица `role → permissions` в `app/permissions.py`.

## 4. Chat

- Существующего чата нет.
- Реализован собственный messaging за интерфейсом `ChatAdapter` (`app/modules/family_messaging/adapter.py`) с **жёсткой изоляцией по `family_id`**.
- DB-level гарантия принадлежности: составной внешний ключ `message(conversation_id, family_id) → conversation(id, family_id)` гарантирует `message.family_id == conversation.family_id`.

## 5. Realtime

- WebSocket-инфраструктуры нет.
- Введён интерфейс `RealtimeGateway` (`app/realtime/gateway.py`) и реализация `PollingRealtimeGateway` (no-op publish): клиенты получают данные через REST-пагинацию (`GET /messages`, `GET /safety-events`, `GET /notifications`).
- Интерфейс позволяет позже подключить WebSocket без изменения бизнес-логики.

## 6. Notifications

- Push-инфраструктуры нет и **push не делаем** (по ТЗ).
- Введён `NotificationDispatcher` (`app/modules/family_notifications/dispatcher.py`) — только **in-app** уведомления (строки в таблице `notifications`).
- SOS рассылает уведомления `OWNER`/`ADULT`, **исключая инициатора**.

## 7. Migrations

- Существующих миграций нет.
- Настроен Alembic (`alembic/env.py`) + первичная миграция со всеми constraints (partial unique indexes, составной FK).
- Для dev/тестов схема также может создаваться напрямую из метаданных (`Base.metadata.create_all`).

## 8. Tests

- Существующих тестов нет.
- Добавлен набор pytest, покрывающий все обязательные сценарии ТЗ (см. `tests/`).

## 9. Что переиспользовать

Ничего — переиспользовать нечего (репозиторий пуст). Всё создаётся с нуля.

## 10. Что НЕ трогать

- Не создаём вторую модель `User`.
- Не строим мессенджер/суперапп, личные чаты, push, in-app VoIP, ИИ, игру, оплату, архив, роль `GUEST`.
- Не вводим WebSocket на MVP-1 (только интерфейс + polling).

## 11. Риски

- **Конкурентность single-use invite**: решается атомарным условным UPDATE + partial unique index активного членства; на SQLite сериализуется, на Postgres — корректно при изоляции.
- **SQLite и partial unique / составной FK**: используются `Index(..., sqlite_where=...)` и `ForeignKeyConstraint`; в тестах включается `PRAGMA foreign_keys=ON`.
- **Терминал не работает**: невозможно прогнать тесты в этой сессии — проверку запуском выполняет разработчик.
- **Рабочая папка IDE = none**: файлы создаются по абсолютному пути `/Users/artempobedinskij/semiya`.
- **IDOR/приватность**: на чужие ресурсы возвращается 404 (не 403), чтобы не раскрывать существование.

## 12. Решение: reuse / separate / hybrid

**SEPARATE (standalone, greenfield).** Существующего продукта нет, интегрировать не во что. Чат/realtime/notifications реализованы за интерфейсами-адаптерами, чтобы при появлении общей платформы их можно было заменить без переписывания бизнес-логики (заложен hybrid-ready дизайн).
