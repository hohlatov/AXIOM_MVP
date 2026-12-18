# ARCHITECTURE — архитектура AXIOM

Актуально на **09.10.2026**. Владелец: Александр. Описывает систему **как она есть сейчас**.
Документ [01-current-architecture.md](architecture/01-current-architecture.md) — история на 11.09.2026 (до cookie-сессии, ИИ-сервиса и CI).

---

## 1. Схема

```
Браузер ──HTTPS──► frontend (Next.js 16) ──fetch, cookie──► backend (FastAPI) ──► PostgreSQL 16
                                                                 │              ──► Redis (лимиты, токены сброса пароля)
                                                                 └─ X-Service-Token ──► axiom-ai (ИИ-сервис Валентины) ──► LLM
```

Один монолит (frontend + backend) и отдельный ИИ-сервис. Микросервисов нет и не планируется до реальной нагрузки
([02-target-architecture.md](architecture/02-target-architecture.md)).

## 2. Компоненты

| Компонент | Технологии | Где | Отвечает за |
|---|---|---|---|
| Frontend | Next.js 16.4 (App Router, клиентские страницы), React 18, TypeScript, Tailwind CSS, KaTeX | `axiom-frontend/` | Экраны, сессия через cookie, события аналитики |
| Backend | FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic | `axiom-backend/` | Бизнес-логика, правила обучения, авторизация, лимиты |
| БД | PostgreSQL 16 | compose `db` | Пользователи, попытки, сессии обучения, ошибки, карта навыков |
| Кэш | Redis | compose `redis` | Лимиты запросов, одноразовые токены сброса пароля |
| ИИ-сервис | FastAPI-сервис Валентины, RAG по базе знаний, адаптер LLM `app/llm.py` | `axiom-ai/` | Ответы ассистента; доступ только по `X-Service-Token`, во внутренней сети |

## 3. Backend: модули

| Роутер (`/api/v1`) | Что делает |
|---|---|
| `auth` | Регистрация, вход, refresh, выход, `me`, VK ID, сброс пароля, удаление аккаунта (`delete-account`: всё каскадом + события аналитики) |
| `path` | Цель ученика, путь из 7 тем, входная диагностика |
| `lessons` | Занятие: старт, следующий шаг, ответ, действие развилки, завершение |
| `trainer` | Тренажёр для занятий и журнала ошибок: следующее задание, ответ, **карта навыков** (`/skill-map`) |
| `daily` | «Пятиминутка»: дневной набор из 5 заданий и серия |
| `reminders` | Настройки напоминаний на почту, отписка по ссылке; рассылку делает процесс `python -m app.reminders` |
| `classes` | Кабинет учителя: классы, вступление по коду, тепловая карта (только сводки), задания |
| `forecast` | Прогноз баллов ОГЭ и готовность (`/progress/oge-forecast`) по попыткам ОГЭ и навыков |
| `skills` | «Навыки»: каталог Валентины, следующее задание с адаптивной сложностью, ответ (сами / модель / самопроверка), теория с кешем |
| `oge` | Варианты ОГЭ: каталог номеров, задания по номеру, блоки 1–5, вариант 1–25 (сессия `mode="oge_variant"`), краткий ответ 1–19, проверка развёрнутого решения 20–25 через ИИ-сервис (`/api/grade/task`) и последнее решение |
| `progress` | XP, уровень, ритм недели, журнал ошибок, настройки |
| `rhythm` | Паузы ритма |
| `assistant` | Чат с ИИ-ассистентом и история |
| `events` | Приём событий аналитики (в том числе анонимных) |
| `feedback` | «Сообщить о проблеме» |
| `dashboard`, `diagnostics` | Старые экраны до «Пути»; диагностика ИИ — заготовка по старому контракту |

Правила обучения — в `app/core/`: `path.py` (путь, пререквизиты, повторения), `lesson.py` (этапы занятия, подстройка сложности,
«застрял»), `progress.py` (состояния владения, XP), `error_match.py` (типовые ошибки), `answer_check.py` (сверка ответа).
Контент — в `app/content/`: генераторы заданий и импорт базы знаний (`kb_tasks.json`, флаг `KB_TASKS_ENABLED`).

## 4. Данные

| Таблица | Что хранит |
|---|---|
| `users` | email или VK ID, хэш пароля, класс, согласие родителя и дата, часовой пояс, цель, `token_version` |
| `learning_sessions` | Занятия, повторения и диагностика (поле `mode`) |
| `trainer_tasks` | Задания: генераторы, база знаний и банк ОГЭ (`source`, `external_id`, `skill_id`, `error_hints`, `oge_number`, `visual`, `context_key`; закрытое `grading` — образцы и эталоны части 2; у банка навыков — `skill_title`, `answer_type`, `auto_check`, `workspace_type`) |
| `oge_contexts` | Общие условия блоков 1–5 ОГЭ (текст, картинка, таблица) |
| `oge_submissions` | Развёрнутые решения 20–25 и результат проверки (балл может быть пустым — без модели) |
| `skill_theory` | Теория по навыку, написанная моделью один раз (кеш на всех учеников) |
| `classrooms`, `class_members`, `class_assignments` | Классы учителя, ученики (вступили по коду сами, имя для учителя), задания классу |
| `task_attempts` | Каждая попытка ученика |
| `knowledge_state` | Карта навыков: оценка владения по теме (EWMA) |
| `mistakes` | Журнал ошибок: статус `open` / `reviewed` / `fixed`, код типовой ошибки |
| `xp_events`, `rhythm_pauses` | Геймификация |
| `chat_sessions`, `chat_messages` | Диалоги с ассистентом, источники, графики |
| `analytics_events`, `feedback` | Аналитика и обратная связь |
| `diagnostic_*` | Старая диагностика (заготовка) |

Все данные пользователя удаляются каскадно вместе с ним. Миграции — Alembic, текущая голова `m9b4e1c58d70`.

## 5. Сессия и безопасность

| Мера | Реализация |
|---|---|
| Сессия | httpOnly-cookie `axiom_access` (60 мин), `axiom_refresh` (30 дней, только на `/api/v1/auth`), читаемый маркер `axiom_session`; `SameSite=Lax`, `Secure` по HTTPS |
| CSRF | Изменяющий запрос с cookie требует `X-Requested-With: axiom` и `Origin` = `FRONTEND_URL` |
| Отзыв сессий | `users.token_version` в claim `ver`; сброс пароля отзывает все токены |
| Заголовки | CSP, `nosniff`, `Referrer-Policy`, `Permissions-Policy` (production-сборка) |
| Лимиты (Redis) | Регистрация 40/ч на IP; вход 60/15 мин на IP и 5/15 мин на email; refresh 300/15 мин на IP; VK 60/ч на IP; чат 30/ч; запись 120/мин на ученика. Лимиты по IP рассчитаны на класс за одним школьным IP, от перебора пароля защищает лимит по email |
| ИИ | Сервисный токен; в модель уходят слабые темы и открытые ошибки, без id, email и имени |
| Расход ИИ | Дневной бюджет платных вызовов в Redis (`app/core/ai_budget.py`): на ученика по видам (проверка части 2, ассистент) и общий; без Redis — отказ |
| API-документация | Закрыта по умолчанию (`DOCS_ENABLED`) |

Подробно: [session-cookies.md](security/session-cookies.md), [csp.md](security/csp.md), [security-audit.md](security/security-audit.md).

## 6. Конфигурация

Переменные — в `.env` (шаблон `.env.example`, сам `.env` в git не попадает). Ключевые флаги: `ENABLED_SUBJECTS=math`,
`KB_TASKS_ENABLED=true`, `AI_SERVICE_MOCK`, `AI_SERVICE_URL`, `AXIOM_SERVICE_TOKEN`, `FRONTEND_URL` (CORS и проверка Origin),
`NEXT_PUBLIC_API_URL` (вшивается в сборку фронтенда: после изменения — пересборка).

## 7. Окружения

| Окружение | Как запускается | Состояние |
|---|---|---|
| Dev | `docker compose up` (db, redis, backend с `--reload` и миграциями при старте, ai, frontend) | работает |
| Метрики | `python -m app.metrics_report` (в контейнере backend): воронка, активация, D1/D7, WAPS10 | по запросу |
| Демо-данные | `DEMO_PASSWORD=... python -m app.demo_seed` (в контейнере backend): пересоздаёт `demo_masha@example.com` и `demo_dima@example.com` | для показа |
| Прод | `deploy/prod/` — compose за Caddy с HTTPS, https://goaxiom.ru | см. [deploy/prod.md](deploy/prod.md); стенд для коллег `deploy/share` удалён 16.10.2026 |
| Production | VPS в РФ (2 vCPU / 4 ГБ), Caddy с HTTPS, бэкапы, мониторинг | **нет**, P0 — [TASKS.md](TASKS.md) |

## 8. Качество

| Что | Сколько | Как запустить |
|---|---|---|
| Backend (pytest, настоящие Postgres и Redis) | 297 | `cd axiom-backend && pytest -q` (БД `axiom_test`) |
| Frontend unit (Vitest) | 104 | `npm test` |
| E2E (Playwright) | 17 | `npx playwright test` |
| CI (GitHub Actions) | 7 задач на каждый push | [ci.md](qa/ci.md) |

## 9. Нагрузка (замер, [hypotheses-engineering.md](product/archive/hypotheses-engineering-2026-10.md))

- Один процесс backend: **200 одновременных учеников**, p95 ответа в занятии ≤ 61 мс, 0% ошибок; колено 200–300; потолок ≈ 35 запросов/с.
- Наши накладные расходы на чат ≈ 22 мс; задержку определяет модель (p50 4 с, p95 9,5 с).
- «Зависший» ИИ-сервис не влияет на занятие (p95 43 мс).

## 10. Известные ограничения

Открытые пункты техдолга — [technical-debt.md](architecture/technical-debt.md): таймаут ИИ 20 с без предохранителя (C3), нет линтера
backend (M2), темы — строки без справочника (M3), нет части индексов (M5) и пагинации (M6), нет CHECK-ограничений (L3),
логи не структурированы (L6), в CSP есть `'unsafe-inline'` для скриптов.
