#!/usr/bin/env bash
# Ежедневный дамп базы (cron ставит deploy.sh): ~/axiom/backups/axiom-ГГГГ-ММ-ДД.sql.gz, хранится 14 дней.
# Дамп лежит на том же диске — от ошибки в данных спасает, от потери сервера нет: копию стоит регулярно
# забирать к себе (scp) или в объектное хранилище (docs/deploy/prod.md).
set -euo pipefail
cd "$(dirname "$0")"
out="backups/axiom-$(date +%F).sql.gz"
docker compose exec -T db pg_dump -U axiom --no-owner axiom | gzip > "$out.tmp"
mv "$out.tmp" "$out"
find backups -name 'axiom-*.sql.gz' -mtime +14 -delete
echo "$(date -Is) $out $(du -h "$out" | cut -f1)"
