#!/usr/bin/env bash
# Ежедневный дамп базы (cron ставит deploy.sh): ~/axiom/backups/axiom-ГГГГ-ММ-ДД.sql.gz, хранится 14 дней.
# Дамп лежит на том же диске — от ошибки в данных спасает, от потери сервера нет. Поэтому вторая копия, зашифрованная,
# уходит в объектное хранилище (S3), если в .env заданы BACKUP_S3_* и рядом лежит открытый ключ backup-key.asc.
# Настройка и восстановление — docs/deploy/prod.md, «Копия вне сервера». Старые копии там удаляет само хранилище.
set -euo pipefail
cd "$(dirname "$0")"
out="backups/axiom-$(date +%F).sql.gz"
docker compose exec -T db pg_dump -U axiom --no-owner axiom | gzip > "$out.tmp"
mv "$out.tmp" "$out"
# Политика обещает не больше 14 дней; find считает полные сутки, поэтому +12. Звёздочка в конце – и недописанные .tmp
find backups -name 'axiom-*.sql.gz*' -mtime +12 -delete
echo "$(date -Is) $out $(du -h "$out" | cut -f1)"

# --- Вторая копия вне сервера. Обычная к этому моменту уже записана: сбой ниже её не портит, код выхода — 1.
setting() { sed -n "s/^$1=//p" .env | tail -1 | sed 's/[[:space:]]#.*//; s/[[:space:]]*$//' | tr -d "\r\"'"; }   # .env не выполняем, берём только нужные строки
bucket="$(setting BACKUP_S3_BUCKET)"
[ -n "$bucket" ] || exit 0
endpoint="$(setting BACKUP_S3_ENDPOINT)"; endpoint="${endpoint:-https://s3.cloud.ru}"
region="$(setting BACKUP_S3_REGION)"; region="${region:-ru-central-1}"
# Логин Cloud.ru вида «тенант:ключ» curl разрезал бы по двоеточию; запись через точку равнозначна
login="$(setting BACKUP_S3_KEY_ID)"; login="${login/:/.}"
fail() { echo "$(date -Is) вторая копия НЕ отправлена: $1"; exit 1; }
[ -n "$login" ] || fail "в .env нет BACKUP_S3_KEY_ID"
[ -s backup-key.asc ] || fail "нет открытого ключа backup-key.asc"

work="$(mktemp -d)"
trap 'rm -r "$work"' EXIT
# На сервере только открытый ключ: зашифровать можно, прочитать — нет
gpg --homedir "$work" --batch --quiet --trust-model always --recipient-file backup-key.asc \
  --output "$work/copy.gpg" --encrypt "$out" 2>"$work/err" || fail "шифрование: $(tail -1 "$work/err")"
# Ключ доступа — через stdin: в аргументах команды он был бы виден в ps
printf 'user = "%s:%s"\n' "$login" "$(setting BACKUP_S3_SECRET)" |
  curl -K - -sS --fail --retry 3 --retry-delay 20 --connect-timeout 20 --max-time 600 --aws-sigv4 "aws:amz:$region:s3" \
    -T "$work/copy.gpg" "$endpoint/$bucket/$(basename "$out").gpg" >/dev/null 2>"$work/err" || fail "$(tail -1 "$work/err")"
date -Is > backups/remote-copy.ok          # возраст этой отметки проверяет selfcheck.sh
echo "$(date -Is) вторая копия отправлена: $(basename "$out").gpg"
