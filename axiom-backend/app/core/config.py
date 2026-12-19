from datetime import date
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str

    # Redis
    redis_url: str = "redis://redis:6379/0"

    # Auth
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30

    # VK OAuth
    vk_client_id: str = ""
    vk_client_secret: str = ""   # не нужен VK ID (id.vk.ru): обмен кода — PKCE и, для конфиденциального приложения, service_token
    vk_redirect_uri: str = ""
    vk_service_token: str = ""   # «Сервисный ключ доступа» из кабинета VK ID (app/core/vk_oauth.py)

    # Secure-флаг cookie сессии (app/core/auth_cookies.py). None — по схеме FRONTEND_URL (https → Secure);
    # явное значение нужно, если TLS завершается на прокси, а FRONTEND_URL задан иначе.
    cookie_secure: bool | None = None

    # Email (пока консольный backend — см. app/core/email.py)
    mail_from: str = "no-reply@axiom.local"
    frontend_url: str = "http://localhost:3000"

    # SMTP (Yandex Cloud Postbox или любой другой SMTP-провайдер).
    # Если smtp_host пуст — email.py падает обратно на консольный backend,
    # так что для локальной разработки ничего настраивать не нужно.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    # Документация API (/docs, /redoc, /openapi.json) отдаёт всю схему любому, кто знает адрес, поэтому по умолчанию
    # выключена. Для разработки включается DOCS_ENABLED=true (dev-compose это делает).
    docs_enabled: bool = False

    # Предметы, доступные ученикам. MVP — только математика (docs/architecture/ai-integration.md,
    # решение 4); русский язык включается добавлением в список и появлением контента.
    enabled_subjects: str = "math"  # через запятую: "math" или "math,russian"

    # Задания из базы знаний Валентины (app/content/kb_tasks.json). Закрытое тестирование — включено;
    # перед открытым запуском нужны лицензия на материалы и ревью методиста (ai-integration.md, раздел 11).
    kb_tasks_enabled: bool = True

    # Банк вариантов ОГЭ из сервиса Валентины (app/content/oge_bank.json): экраны «Варианты ОГЭ». Условия те же,
    # что у базы знаний: закрытое тестирование, лицензия ФИПИ и ревью методиста — до открытого запуска.
    oge_tasks_enabled: bool = True
    # Банк «Навыков» Валентины (app/content/skills_bank.json, фаза 3): каталог навыков, задания, теория.
    skills_enabled: bool = True
    # Практика по шагам из движка Валентины (/api/v1/practice): какие номера открыты ученикам. Как у неё — все
    # 1–25. Модель нужна только там, где проверяют записанное решение (часть 2), и для «Спросить ИИ».
    practice_numbers: str = ",".join(str(n) for n in range(1, 26))
    # занятия «Пути» по темам из CARD_TOPICS берут цель и карточки из её движка (app/core/lesson_cards.py);
    # выключено или сервис недоступен — на нашем банке, как раньше
    lesson_cards_enabled: bool = True
    # Входная диагностика по номерам 6–19 на движке Валентины (app/core/placement_oge.py). false — прежняя: по 2 задания
    # на тему пути из нашего банка. При сбое её сервиса на старте диагностика тоже идёт по-прежнему.
    oge_placement_enabled: bool = True

    # AI service (Valentina)
    ai_service_url: str = "http://localhost:8100"
    ai_service_timeout_seconds: int = 20
    # Ответ ассистента — поиск по методичкам + генерация GigaChat, заметно дольше остальных вызовов (02.11 первый
    # вопрос не укладывался в 20 с) — свой таймаут, чтобы не удлинять ожидание в диагностике.
    ai_chat_timeout_seconds: int = 60

    # Журнал действий пользователей (docs/security/user-action-log.md): сколько дней храним записи user_actions.
    user_actions_retention_days: int = 180

    # Эксперимент на двух группах (docs/product/experiment-groups.md). Выключен — все в full, новых не распределяем.
    # Включается в момент старта эксперимента: группы назначаются регистрирующимся с этого момента.
    experiment_enabled: bool = False
    # Проверка развёрнутого решения моделью дольше ответа в чате (до 700 токенов JSON) — отдельный таймаут.
    ai_grade_timeout_seconds: int = 45
    # Проверка части 2 ОГЭ моделью тратит деньги с ключа (≈ 1 вызов LLM на каждое «Проверить»). Пока выключена:
    # решение сохраняется, ученик сверяется с образцом по критериям; в сервис ИИ запрос не уходит вовсе.
    oge_ai_grading_enabled: bool = False
    # Дневной бюджет платных вызовов модели (app/core/ai_budget.py), сутки по Москве. Общий лимит — потолок расхода
    # на всё приложение; лимиты на ученика не дают одному аккаунту съесть общий.
    ai_daily_limit_global: int = 1000
    ai_daily_limit_oge_grade_per_user: int = 20
    ai_daily_limit_chat_per_user: int = 40
    ai_daily_limit_skill_check_per_user: int = 40   # проверка моделью заданий навыков с ответом-выражением, текстом
    ai_daily_limit_theory_per_user: int = 10        # новая теория по навыку (готовая из кеша — бесплатно)
    ai_daily_limit_hint_per_user: int = 30          # подсказки 1–4 к заданиям ОГЭ 1–19 (без модели — шаблоны)
    ai_daily_limit_together_per_user: int = 60      # шаги «Решаем вместе» (каждый шаг — вызов модели)
    # Метрики пилота (/admin/metrics): кому доступны и чьи аккаунты не считать (тестовые, e2e, демо)
    admin_emails: str = ""   # через запятую; пусто — страница метрик недоступна никому
    metrics_exclude_email_suffix: str = "@example.com"
    # Обзор админки: каталог бэкапов и самопроверки (на сервере — ~/axiom/backups, подключён только для чтения)
    backups_dir: str = "/backups"
    app_version: str = ""   # тег выкладки (TAG из deploy.sh)
    # План до экзамена (app/api/v1/plan.py): ориентир даты ОГЭ по математике; точную дату объявляет расписание
    oge_exam_date: date = date(2027, 5, 27)
    ai_service_token: str = ""  # X-Service-Token; должен совпадать с AXIOM_SERVICE_TOKEN у axiom-ai
    ai_service_mock: bool = True  # true = не ходит по сети, отдаёт тестовые данные (см. app/core/ai_client.py)


settings = Settings()
