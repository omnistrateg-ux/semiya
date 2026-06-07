# FAMILY_CELL_IMPLEMENTATION_REPORT.md

Отчёт о реализации MVP-1 продукта «Семейная ячейка».

## 1. Что найдено

Репозиторий `/Users/artempobedinskij/semiya` был **пустым** (ни кода, ни `.git`,
ни существующего продукта/`User`/чата/realtime). Полный аудит — в
`FAMILY_CELL_AUDIT.md`. Решение: **standalone (greenfield)**.

Дополнительно: терминал окружения не выполняет команды (зависает на старте), поэтому
код и тесты написаны файлами, а установка зависимостей / прогон `pytest` и Alembic
выполняются разработчиком вручную (см. README).

## 2. Что переиспользовано

Ничего — переиспользовать было нечего. Всё создано с нуля. При этом заложены
интерфейсы-адаптеры (`ChatAdapter`, `RealtimeGateway`, `NotificationDispatcher`),
позволяющие в будущем подключиться к общей платформе без переписывания логики.

## 3. Что добавлено

### Структура
```
app/
  main.py
  core/         config, database, security, deps, timeutils, pagination, errors
  models/       user, family, messaging, safety, notification, audit, enums
  permissions.py
  modules/
    family_core/        service, access
    family_messaging/   adapter (ChatAdapter), service
    family_safety/      service
    family_notifications/ dispatcher, service
    family_audit/       service
  realtime/     gateway (RealtimeGateway + PollingRealtimeGateway)
  schemas/      auth, family, member, invite, message, safety, notification
  api/routers/  auth, families, invites, safety, notifications
alembic/        env.py + versions/0001_initial.py
tests/          conftest, helpers + 7 файлов тестов
pyproject.toml, alembic.ini, .env.example, README.md
```

### Модули (5)
- `family_core` — семьи, приглашения (атомарный single-use accept), участники
  (роли, защита последнего OWNER), запись аудита.
- `family_messaging` — `ChatAdapter` с изоляцией по `family_id`, текстовые и
  системные сообщения, публикация в `RealtimeGateway`.
- `family_safety` — SOS (идемпотентность по `dedup_key`) + системное сообщение +
  рассылка уведомлений OWNER/ADULT (кроме инициатора); статусы HOME/OK; ack/resolve;
  cancel_own.
- `family_notifications` — `NotificationDispatcher` (in-app), список и пометка
  прочитанным (IDOR → 404).
- `family_audit` — запись и выборка `AuditLog`.

## 4. Модели (8 + единственный User)

| Модель | Назначение | Ключевые ограничения |
|---|---|---|
| `User` | Единственная модель пользователя | unique email |
| `FamilyCell` | Семья | — |
| `FamilyMember` | Членство и роль | partial unique `(user_id, family_id) WHERE status=ACTIVE` |
| `FamilyInvite` | Приглашение | unique `code`; роль ≠ OWNER (в сервисе) |
| `Conversation` | Беседа семьи (MAIN) | unique `(id, family_id)` для составного FK |
| `Message` | Сообщение | составной FK `(conversation_id, family_id) → conversations(id, family_id)` |
| `SafetyEvent` | SOS/HOME/OK | partial unique `(family_id, dedup_key) WHERE status=ACTIVE` |
| `Notification` | In-app уведомление | привязка к получателю `user_id` |
| `AuditLog` | Журнал действий | — |

`SafetyEvent` содержит: `type(SOS|HOME|OK)`, `status(ACTIVE|ACKED|RESOLVED|CANCELLED)`,
`triggered_by`, `created_at`, `cancel_deadline_at`, `acked_by/acked_at`,
`resolved_by/resolved_at`, `dedup_key`.

## 5. Роли и права (deny by default) — `app/permissions.py`

- **OWNER**: управление семьёй/приглашениями/ролями/участниками/аудит + все права ADULT.
- **ADULT**: чат, статусы, SOS, просмотр SOS, ack/resolve, call.
- **CHILD/ELDER**: чат, статусы, SOS, просмотр SOS, отмена своего SOS, call. Без
  управления, без ack/resolve.
- SOS инициирует любой участник; уведомления → OWNER/ADULT, кроме инициатора.
- `call` = `tel:` (клиентское действие; in-app VoIP не реализуется).

## 6. Инварианты

- Чужой ресурс по ID → **404** (приватность): семьи, `safety-events`, `notifications`.
- Нельзя принять expired/used/revoked invite; invite не назначает OWNER.
- Single-use accept атомарен (условный UPDATE + проверка rowcount; partial unique
  index как страховка) → при гонке создаётся ровно одно членство.
- Нельзя удалить/понизить последнего OWNER (нужен предварительный transfer ownership).
- Non-member не читает/не пишет.
- Идемпотентность SOS по `dedup_key`.
- Пагинация на `messages`, `notifications`, `safety-events`.
- Всё время в UTC (timezone-aware).

## 7. Миграции

- Alembic настроен (`alembic/env.py`, `alembic.ini`).
- `alembic/versions/0001_initial.py` создаёт все таблицы, partial unique индексы и
  составной FK. Применение: `alembic upgrade head`.
- Для тестов схема создаётся из метаданных (`Base.metadata.create_all`).

## 8. Endpoints

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/auth/register` | Регистрация (вспомогательный) |
| POST | `/auth/login` | Логин, выдача токена |
| GET | `/auth/me` | Текущий пользователь |
| POST/GET | `/families` | Создать / список своих семей |
| GET | `/families/{id}` | Семья (404 для чужой) |
| POST | `/families/{id}/invites` | Создать приглашение |
| GET | `/family-invites/{code}` | Информация по коду |
| POST | `/family-invites/{code}/accept` | Принять приглашение |
| GET | `/families/{id}/members` | Список участников |
| PATCH | `/families/{id}/members/{member_id}` | Изменить роль |
| DELETE | `/families/{id}/members/{member_id}` | Удалить участника |
| GET/POST | `/families/{id}/messages` | Чат (с пагинацией) |
| POST | `/families/{id}/safety/sos` | Отправить SOS |
| POST | `/families/{id}/safety/status` | Статус HOME/OK |
| GET | `/families/{id}/safety-events` | События безопасности (пагинация) |
| POST | `/safety-events/{id}/ack` | Принять SOS (OWNER/ADULT) |
| POST | `/safety-events/{id}/resolve` | Закрыть SOS (OWNER/ADULT) |
| POST | `/safety-events/{id}/cancel` | Отменить свой SOS (CHILD/ELDER) |
| GET | `/notifications` | Свои уведомления (пагинация) |
| POST | `/notifications/{id}/read` | Пометить прочитанным |

## 9. Тесты

В `tests/` покрыты все обязательные сценарии:
- создание семьи; создатель → OWNER (`test_family_core.py`);
- приём приглашения; блокировка expired/used/revoked; invite не даёт OWNER (`test_invites.py`);
- non-member read/write → 404; member read/write ok; CHILD/ELDER не управляют;
  CHILD не ack/resolve; CHILD отменяет свой SOS (`test_permissions.py`);
- SOS → event + системное сообщение + уведомления OWNER/ADULT (не инициатору);
  идемпотентность SOS; ack/resolve владельцем; сообщение с чужим
  `conversation.family_id` отклонено на уровне БД (`test_safety.py`);
- нельзя удалить/понизить последнего OWNER; transfer ownership; удаление участника
  (`test_members.py`);
- IDOR на `/safety-events/{id}` и `/notifications/{id}` → 404 (`test_idor.py`);
- конкурентное принятие single-use invite → ровно 1 членство (`test_concurrency.py`).

## 10. Как запустить

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head            # схема БД (для прод/дев)
uvicorn app.main:app --reload   # сервер, /docs для Swagger
pytest                          # тесты (используют отдельную временную БД)
```

## 11. Риски и ограничения

- **Тесты не прогонялись в этой сессии**: терминал окружения не выполнял команды.
  Код проверен статически (линтер чистый); функциональную проверку нужно выполнить
  запуском `pytest`.
- **SQLite**: для составного FK включается `PRAGMA foreign_keys=ON`; для конкурентного
  теста — `PRAGMA busy_timeout`. На PostgreSQL ограничения работают нативно.
- **Auth** минимален (учебный JWT на stdlib HMAC). Для прод нужен полноценный
  identity-провайдер, ротация секретов, rate limiting.
- **`call`**: реализован как право; готовая `tel:`-ссылка требует поля телефона у
  `User` (вне MVP-1).

## 12. Следующий этап

- Замена polling на WebSocket через тот же `RealtimeGateway`.
- Эскалация SOS (таймеры, повторные уведомления, дежурный контакт).
- Поле телефона у `User` и endpoint `call` (формирование `tel:`-ссылки).
- Revoke-приглашений endpoint; просмотр аудита (`GET /families/{id}/audit`).
- Перевод на PostgreSQL в проде; нагрузочное тестирование пагинации (cursor-based).
- Полноценный auth (refresh-токены, проверка email).
