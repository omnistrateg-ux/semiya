# «Семейная ячейка» — сводка проекта для ChatGPT

> Этот файл — самодостаточный контекст для ChatGPT/другого ИИ-ассистента.
> Описывает, что за проект, как устроен, что уже сделано и как с ним работать.
> Дата: 2026-06-09. Тесты: **57 passed**. Ветка: `master`.

---

## 1. Что это за продукт

Приватное веб-приложение для одной семьи: **чат + безопасность (SOS) + забота**.
Главные возможности:

- Семья с ролями: **OWNER / ADULT / CHILD / ELDER** (роли `GUEST` нет — по ТЗ).
- Общий **чат** семьи (одна беседа на семью, жёсткая изоляция данных по `family_id`).
- **Безопасность**: тревога **SOS** с окном отмены, подтверждение (ack) и закрытие
  (resolve) взрослыми, статусы «🏠 я дома» / «👌 всё в порядке», **геолокация** в SOS.
- **Приглашения**: одноразовый код + ссылка `/?invite=КОД` + QR; список и отзыв; выход из семьи.
- **Профиль**: смена имени, загрузка фото-аватара, смена и сброс пароля по email.
- **Уведомления**: in-app + **Web Push** (VAPID) на телефон.
- **PWA**: ставится на телефон «на главный экран» без App Store; работает офлайн-каркас.

Интерфейс полностью на русском. Фронтенд — лёгкий SPA на ванильном JS (без сборщиков),
который отдаёт сам бэкенд.

---

## 2. Технологии

| Слой | Выбор |
|---|---|
| Язык | Python 3.11+ (разрабатывалось на 3.14) |
| Web | FastAPI |
| ORM | SQLAlchemy 2.0 (typed, `Mapped[...]`) |
| Миграции | Alembic (0001–0005) |
| Валидация | Pydantic v2 |
| БД | SQLite (dev/тесты), совместимо с PostgreSQL (prod). Время — всегда UTC, timezone-aware |
| Тесты | pytest + Starlette TestClient |
| Push | pywebpush (VAPID) |
| Фронтенд | HTML/CSS/JS без зависимостей и сборки; свой QR-генератор; service worker (PWA) |
| Деплой | systemd + Caddy (авто-HTTPS), скрипт `deploy/deploy.sh` |

Архитектурный принцип: внешние интеграции спрятаны за абстракциями, чтобы
переключать реализацию настройками без правки бизнес-логики:
- **чат** → `ChatAdapter`,
- **realtime** → `RealtimeGateway` (сейчас polling, no-op publish; WebSocket можно добавить позже),
- **email** → `EmailSender` (Console в dev / SMTP в prod),
- **push** → `PushSender` (Null если VAPID не задан / WebPush иначе).

---

## 3. Структура репозитория

```
semiya/
├── app/
│   ├── main.py                  # FastAPI, монтирование /static, /media/avatars, /sw.js
│   ├── permissions.py           # роли, права, матрица ROLE_PERMISSIONS (deny by default)
│   ├── core/                    # config, database, security (stdlib JWT+PBKDF2), errors,
│   │                            #   deps (get_current_user), pagination, timeutils
│   ├── models/                  # User, FamilyCell/Member/Invite, Conversation/Message,
│   │                            #   SafetyEvent, Notification, AuditLog,
│   │                            #   PasswordResetToken, PushSubscription
│   ├── schemas/                 # Pydantic-схемы (auth, family, invite, member, message,
│   │                            #   notification, safety, push)
│   ├── api/routers/             # auth, families, invites, safety, notifications, push
│   ├── modules/                 # бизнес-логика по доменам:
│   │   ├── family_core/         #   семьи, члены, приглашения, выход
│   │   ├── family_messaging/    #   чат (ChatAdapter) + сервис
│   │   ├── family_safety/       #   SOS, статусы, ack/resolve/cancel
│   │   ├── family_notifications/#   in-app dispatcher + сервис
│   │   ├── family_auth/         #   профиль, аватар, смена/сброс пароля
│   │   ├── family_email/        #   EmailSender (Console/SMTP)
│   │   ├── family_push/         #   PushSender (Web Push/Null) + подписки
│   │   └── family_audit/        #   запись и чтение аудит-лога
│   ├── realtime/gateway.py      # RealtimeGateway (PollingRealtimeGateway)
│   └── web/                     # фронтенд PWA:
│       ├── index.html, styles.css, app.js
│       ├── qr.js                #   свой QR-генератор (без CDN)
│       ├── sw.js                #   service worker (кеш + push)
│       ├── manifest.webmanifest, icon.svg, icon-180/192/512.png
├── alembic/                     # env.py + versions/0001..0005
├── deploy/                      # deploy.sh, semiya.service, Caddyfile.tmpl, backup.sh
├── scripts/gen_vapid.py         # генерация VAPID-ключей
├── tests/                       # 12 файлов, 57 тестов
├── pyproject.toml, .env.example, .gitignore
├── FAMILY_CELL_AUDIT.md         # первоначальный аудит/решение по MVP
└── FAMILY_CELL_IMPLEMENTATION_REPORT.md
```

Размер: ~2980 строк Python в `app/`, ~2019 строк фронтенда.

---

## 4. API (24 эндпоинта)

**Auth / профиль**
- `POST /auth/register` — регистрация
- `POST /auth/login` — вход, выдаёт JWT Bearer
- `GET  /auth/me` — текущий пользователь
- `PATCH /auth/me` — смена display_name
- `POST /auth/me/avatar` — загрузка фото (multipart; jpeg/png/webp/gif, ≤2 МБ)
- `POST /auth/change-password` — смена пароля
- `POST /auth/forgot-password` — запрос сброса (письмо со ссылкой; всегда 204)
- `POST /auth/reset-password` — сброс по токену

**Семьи / члены / приглашения**
- `POST /families` — создать (создатель = OWNER, заводится MAIN-беседа)
- `GET  /families` — мои семьи
- `GET  /families/{id}` — семья
- `GET  /families/{id}/members` — участники (с display_name и avatar_url)
- `PATCH /families/{id}/members/{member_id}` — смена роли
- `DELETE /families/{id}/members/{member_id}` — удалить участника
- `POST /families/{id}/leave` — выйти из семьи
- `POST /families/{id}/invites` — создать приглашение
- `GET  /families/{id}/invites` — список активных приглашений
- `DELETE /families/{id}/invites/{invite_id}` — отозвать приглашение
- `GET  /family-invites/{code}` — публичная инфа по коду
- `POST /family-invites/{code}/accept` — принять

**Чат**
- `GET  /families/{id}/messages` — сообщения (пагинация)
- `POST /families/{id}/messages` — отправить

**Безопасность**
- `POST /families/{id}/safety/sos` — SOS (note + опц. lat/lon)
- `POST /families/{id}/safety/status` — статус HOME/OK
- `GET  /families/{id}/safety-events` — журнал
- `POST /safety-events/{id}/ack` — принять (OWNER/ADULT)
- `POST /safety-events/{id}/resolve` — закрыть (OWNER/ADULT)
- `POST /safety-events/{id}/cancel` — отменить свой SOS (в окне отмены)

**Уведомления / Push**
- `GET  /notifications` — список
- `POST /notifications/{id}/read` — отметить прочитанным
- `GET  /push/vapid-public-key` — публичный VAPID-ключ (null если push выключен)
- `POST /push/subscribe` — подписка устройства
- `POST /push/unsubscribe` — отписка

**Прочее**: `GET /health`, `GET /meta/config` (base_url для QR), `GET /` (SPA),
`GET /sw.js`, `/static/*`, `/media/avatars/*`, `/docs` (Swagger), `/redoc`.

---

## 5. Модель ролей и прав

`app/permissions.py`, принцип **deny by default**:
- **OWNER** — управление семьёй, роли, удаление, аудит + всё, что у ADULT.
- **ADULT** — приглашать, ack/resolve SOS, чат, статусы, SOS, звонок.
- **CHILD / ELDER** — чат, статусы, SOS, просмотр SOS, отмена своего SOS. Без управления и ack/resolve.

Защита приватности: чужие/несуществующие ресурсы → **404** (не 403), чтобы не
раскрывать существование. Член семьи без права → 403.

---

## 6. Что сделано (история по коммитам)

1. `dec343d` **MVP-1**: auth, семьи/роли, чат, SOS, in-app уведомления, аудит,
   миграция 0001, базовые тесты. Изоляция чата по `family_id` гарантирована на
   уровне БД (составной FK `message(conversation_id, family_id)`).
2. `818d4a6` Веб-интерфейс на русском (SPA) + укрепление конкурентности инвайтов
   (атомарный single-use захват).
3. `33c33a0` Инвайт-ссылка + **QR** (свой генератор) + редизайн под мобильное.
4. `5f9fcb8` Смена и **сброс пароля по email** (миграция 0002; токен — SHA-256, TTL, одноразовый).
5. `622d639` QR с любого устройства (`/meta/config` → base_url) + совместимость со
   старыми мобильными браузерами (убраны `?.`/`??`).
6. `c146762` **PWA**-установка (service worker, иконки) + деплой-комплект.
7. `29a3fa9` **Управление приглашениями**: список, отзыв, выход из семьи.
8. `75a42a3` **Профиль и аватары** (миграция 0003; файлы в `media/avatars`).
9. `23aeedd` **Геолокация в SOS** (миграция 0004; ссылка на OpenStreetMap).
10. `ad1f7eb` **Push-уведомления** Web Push/VAPID (миграция 0005; pywebpush).

---

## 7. Как запустить локально

```bash
cd ~/semiya
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m alembic upgrade head
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
# открыть http://127.0.0.1:8000/   (Swagger: /docs)
```

Тесты: `.venv/bin/python -m pytest` → **57 passed**.
Дрейф схемы: `.venv/bin/python -m alembic check` → нет дрейфа.

Настройки — через env с префиксом `FAMILY_CELL_` (см. `.env.example`):
`DATABASE_URL`, `JWT_SECRET`, `BASE_URL`, `MEDIA_DIR`, SMTP_*, VAPID_* и т.д.
Если SMTP не задан — письма печатаются в лог (dev). Если VAPID не задан — push выключен.

VAPID-ключи: `.venv/bin/python scripts/gen_vapid.py` → строки для `.env`.

---

## 8. Деплой в прод

Цель: VPS **Hoster.kg, Бишкек (Киргизия)** — `root@176.126.166.94` (тот же
`mega-broker.online` из прошлых проектов). Ключ `~/.ssh/id_ed25519`.

```bash
./deploy/deploy.sh                 # на root@176.126.166.94, домен 176-126-166-94.sslip.io
./deploy/deploy.sh root@IP домен   # на другой сервер/домен
```

`deploy.sh` идемпотентен: ставит python+Caddy, заводит пользователя `semiya`,
venv, генерирует секреты и VAPID **один раз**, накатывает миграции, поднимает
systemd-сервис (Restart=always) и Caddy с **авто-HTTPS** (Let's Encrypt; домен
`*.sslip.io` указывает на IP без настройки DNS), ставит cron-бэкап SQLite.

**Статус на 2026-06-09**: деплой ещё не выполнен. SSH-порт сервера в начале
последней сессии был открыт — можно деплоить. Локально приложение работает,
для телефона использовался временный Cloudflare-туннель (`cloudflared`).

**Важно про push на iPhone**: Web Push в PWA на iOS работает только если
приложение установлено «на главный экран» И открывается по HTTPS (т.е. после
деплоя на постоянный домен, не через localhost).

---

## 9. Демо-данные (если засеяны)

Семья «Семья Ивановых», пароль у всех `family123`:
`mama@demo.ru` (OWNER), `papa@demo.ru` (ADULT), `sonya@demo.ru` (CHILD),
`ded@demo.ru` (ELDER). У мамы и Сони — фото-аватары, есть переписка, статусы и
активный SOS с координатами Бишкека.

---

## 10. Известные ограничения / возможные доработки

- Realtime — это polling (опрос REST каждые ~3,5 с), не WebSocket (интерфейс заложен).
- Одна семья на пользователя в UI (бэкенд поддерживает несколько; берётся первая).
- Нет: личных чатов, вложений в чат, звонков, оплаты, передачи владения отдельной
  кнопкой (делается сменой роли на OWNER).
- SOS-уведомления и push — синхронные (best-effort, ошибки не ломают запрос);
  при росте нагрузки стоит вынести в фоновую очередь.
- Перенос на PostgreSQL: код совместим (partial unique indexes, составной FK),
  достаточно сменить `DATABASE_URL` и прогнать миграции.

---

## 11. Подсказки для ИИ-ассистента

- Бизнес-логика — в `app/modules/<домен>/service.py`; роутеры тонкие.
- Любая новая внешняя интеграция — за абстракцией с Null/Console-фолбэком и
  подменой в тестах (`set_email_sender`, `set_push_sender`).
- Время — только через `app/core/timeutils.utcnow()`; БД хранит UTC без суффикса,
  фронт дописывает «Z» при парсинге.
- При изменении статики бампать версию `?v=N` в `index.html` и `sw.js`
  (и имя кеша `family-cell-vN`), иначе телефоны возьмут старое из кеша.
- Во фронте НЕ использовать `?.`/`??` — ломают старые мобильные браузеры.
- После изменения моделей: добавить миграцию и проверить `alembic check`
  (нет дрейфа). Для уникальности колонки использовать `unique=True, index=True`,
  чтобы совпадало с unique-индексом в миграции.
- Каждая фича — с pytest-тестами; приватность проверять (404 на чужое).
