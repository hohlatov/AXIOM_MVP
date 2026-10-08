# CI: что проверяется на каждый push и как повторить локально

Workflow — [.github/workflows/ci.yml](../../.github/workflows/ci.yml). Запускается на push в `main`, на каждый pull request
и раз в неделю (по понедельникам: новые уязвимости появляются без единого нашего коммита).

## Что проверяется

| Задание | Что ловит | Повторить локально |
|---|---|---|
| **backend — тесты и миграции** | поломку логики, API, правил обучения; сломанные миграции (вверх на чистой БД, вниз на шаг, снова вверх) | см. ниже |
| **frontend — типы, линтер, сборка** | ошибки типов, нарушения правил ESLint, падение `next build` | `cd axiom-frontend && npm ci && npx tsc --noEmit && npx eslint . && npm run build` |
| **зависимости frontend** | уязвимости уровня high и выше в рабочих зависимостях | `cd axiom-frontend && npm audit --omit=dev --audit-level=high` |
| **docker compose** | опечатки в `docker-compose.yml` и `deploy/share/docker-compose.yml` | `cp .env.example .env && docker compose config -q` |
| **образ backend / frontend** | поломку `Dockerfile` (то, что тесты не видят) | `docker build axiom-backend`, `docker build axiom-frontend` |

Красный `audit` не означает сломанный код: он краснеет, когда появилась новая публикация об уязвимости. Реакция — обновить
пакет, а не чинить тест.

## Тесты backend локально

Нужны Postgres и Redis (поднимаются из `docker-compose.yml`: `docker compose up -d db redis`) и база `axiom_test`:

```bash
docker compose exec db psql -U axiom -d axiom -c "CREATE DATABASE axiom_test"   # один раз
cd axiom-backend
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt        # Windows; на Linux/macOS — .venv/bin/pip
.venv/Scripts/python -m pytest -q
```

Важно:
- Тесты используют `axiom_test` и Redis-индекс 1 (значения по умолчанию в `tests/conftest.py`) и **пересоздают таблицы**.
  Никогда не направляйте их на рабочую базу `axiom`.
- Не запускайте два прогона одновременно: они делят одну тестовую БД.
- Ставьте зависимости в виртуальное окружение: системный Python на Windows не содержит `tzdata`, и тесты с часовыми поясами
  падают (в `requirements.txt` он есть).

## Чего CI не делает (осознанно)

- **Сервис `axiom-ai`** (зона Валентины): образ ~5,6 ГБ, модель эмбеддингов. Контракт с ним охраняют тесты backend.
  Его собственные тесты запускаются локально (`axiom-ai/backend`).
- **Тестов frontend нет**: проверяются только типы, линтер и сборка. Дымовые тесты на ключевой путь — следующая пачка.
- **Деплоя нет**: CI только проверяет. Выкладка по-прежнему ручная.

## Как сделать CI обязательным

В GitHub: Settings → Branches → правило для `main` → *Require status checks to pass* и отметить задания выше.
Пока правила нет, красный CI ничего не блокирует: он только сообщает.
