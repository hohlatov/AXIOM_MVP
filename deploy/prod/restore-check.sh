#!/usr/bin/env bash
# Проверка бэкапа: разворачивает дамп во ВРЕМЕННЫЙ Postgres (отдельный контейнер без портов наружу) и сверяет
# число строк в ключевых таблицах с рабочей базой. Рабочую базу только читает (SELECT count). Запуск на сервере:
#
#   ~/axiom/restore-check.sh                         # последний ночной дамп
#   ~/axiom/restore-check.sh backups/axiom-2026-10-14.sql.gz
#   ~/axiom/restore-check.sh --fresh                 # свежий дамп сейчас — числа должны совпасть с рабочей базой
#
# Бэкап, из которого ни разу не восстанавливались, — не бэкап. Запускать после изменений схемы и раз в месяц.
set -euo pipefail
cd "$(dirname "$0")"

if [ "${1:-}" = "--fresh" ]; then
  dump="$(mktemp /tmp/axiom-fresh-XXXX.sql.gz)"
  docker compose exec -T db pg_dump -U axiom --no-owner axiom | gzip > "$dump"
  cleanup_dump=1
else
  dump="${1:-$(ls -1t backups/axiom-*.sql.gz | head -1)}"
  cleanup_dump=0
fi
[ -s "$dump" ] || { echo "дамп не найден или пуст: $dump"; exit 1; }

name="axiom-restore-check-$$"
# -v: вместе с контейнером удалить его безымянный том — в нём копия данных учеников
trap 'docker rm -f -v "$name" >/dev/null 2>&1 || true; [ "$cleanup_dump" = 1 ] && rm -f "$dump"' EXIT

echo "== дамп: $dump ($(du -h "$dump" | cut -f1))"
gzip -t "$dump"
docker run -d --name "$name" -e POSTGRES_USER=axiom -e POSTGRES_PASSWORD=check -e POSTGRES_DB=axiom \
  pgvector/pgvector:pg16 >/dev/null
for _ in $(seq 1 60); do
  docker exec "$name" pg_isready -U axiom -q 2>/dev/null && break
  sleep 1
done
sleep 2   # первый запуск образа перезапускает сервер после инициализации

start=$(date +%s)
gunzip -c "$dump" | docker exec -i "$name" psql -U axiom -d axiom -q -v ON_ERROR_STOP=1 >/dev/null
echo "== восстановлено за $(( $(date +%s) - start )) с"

TABLES="users task_attempts trainer_tasks knowledge_state mistakes learning_sessions oge_submissions chat_messages feedback analytics_events"
count() {  # $1 — psql в нужном контейнере
  for t in $TABLES; do printf '%s=%s ' "$t" "$($1 -tAc "select count(*) from $t")"; done
}
restored=$(count "docker exec $name psql -U axiom -d axiom")
live=$(count "docker compose exec -T db psql -U axiom -d axiom")
version=$(docker exec "$name" psql -U axiom -d axiom -tAc "select version_num from alembic_version")

printf '\n%-20s %10s %10s\n' "таблица" "из дампа" "в работе"
for t in $TABLES; do
  r=$(tr ' ' '\n' <<<"$restored" | grep "^$t=" | cut -d= -f2)
  l=$(tr ' ' '\n' <<<"$live" | grep "^$t=" | cut -d= -f2)
  printf '%-20s %10s %10s\n' "$t" "$r" "$l"
done
echo "миграция в дампе: $version"
[ "$(tr ' ' '\n' <<<"$restored" | grep '^users=' | cut -d= -f2)" -gt 0 ] || { echo "ОШИБКА: в дампе нет пользователей"; exit 1; }
echo "== ок: дамп разворачивается (ночной дамп отстаёт от рабочей базы на изменения с 03:30)"
