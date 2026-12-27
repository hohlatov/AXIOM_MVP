#!/usr/bin/env bash
# Самопроверка сервера (cron каждые 10 минут, ставит deploy.sh): то, чего не видит внешний сторож.
#   - /health (база и Redis), все сервисы compose запущены, диск < 85 %, ночной бэкап моложе 26 ч (и вторая копия вне сервера, если настроена), память > 250 МБ.
# Письмо — только при смене состояния (сломалось / починилось) и повтор раз в 6 ч, пока не починено.
# Шлёт системный python3 по SMTP из .env (SMTP_HOST и др.), а не backend — письмо уйдёт, даже если backend упал.
# Кому: ALERT_EMAIL, иначе первая почта из ADMIN_EMAILS. Без SMTP — только запись в selfcheck.log.
# Внешний сторож (сервер целиком недоступен) — отдельно, docs/deploy/prod.md, «Мониторинг».
set -uo pipefail
cd "$(dirname "$0")"
STATE=.selfcheck.state
LOG=backups/selfcheck.log
problems=()

code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://localhost/health || echo 000)
[ "$code" = 200 ] || problems+=("/health отвечает $code")

expected=$(docker compose config --services | sort)
running=$(docker compose ps --status running --format '{{.Service}}' | sort)
missing=$(comm -23 <(echo "$expected") <(echo "$running") | tr '\n' ' ')
[ -z "${missing// }" ] || problems+=("не запущены: $missing")

disk=$(df --output=pcent / | tail -1 | tr -dc '0-9')
[ "$disk" -lt 85 ] || problems+=("диск заполнен на $disk %")

latest=$(ls -1t backups/axiom-*.sql.gz 2>/dev/null | head -1)
if [ -z "$latest" ]; then
  problems+=("нет ни одного бэкапа")
elif [ $(( $(date +%s) - $(stat -c %Y "$latest") )) -gt $(( 26 * 3600 )) ]; then
  problems+=("последний бэкап старше 26 ч: $latest")
fi

# Вторая копия (backup.sh): проверяем, только когда хранилище настроено
if grep -q '^BACKUP_S3_BUCKET=.' .env 2>/dev/null; then
  sent=$(stat -c %Y backups/remote-copy.ok 2>/dev/null || echo 0)
  [ $(( $(date +%s) - sent )) -le $(( 26 * 3600 )) ] || problems+=("вторая копия базы не уходила больше 26 ч: backups/backup.log")
fi

mem=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
[ "$mem" -gt 250 ] || problems+=("свободной памяти $mem МБ")

now=$(date +%s)
# Состояние — для «Обзора» админки (backend читает каталог бэкапов только для чтения)
python3 -c 'import json,sys; print(json.dumps({"checked_at": sys.argv[1], "problems": sys.argv[2:]}, ensure_ascii=False))'   "$(date -Is)" "${problems[@]}" > backups/selfcheck.json.tmp && mv backups/selfcheck.json.tmp backups/selfcheck.json
signature=$(printf '%s\n' "${problems[@]:-}" | sed 's/[0-9]\+ %/N %/; s/памяти [0-9]\+/памяти N/' | md5sum | cut -c1-12)
{ read -r last_sig last_sent < "$STATE"; } 2>/dev/null || { last_sig=none; last_sent=0; }

if [ ${#problems[@]} -eq 0 ]; then
  [ "$last_sig" = none ] || [ "$last_sig" = ok ] || notify=recovered
  echo "ok 0" > "$STATE"
else
  if [ "$signature" != "$last_sig" ] || [ $(( now - last_sent )) -gt $(( 6 * 3600 )) ]; then notify=problem; fi
fi

if [ -n "${notify:-}" ]; then
  if [ "$notify" = problem ]; then
    # Письмо с ящика самому себе mail.ru кладёт в папку «Письма себе» (INBOX/ToMyself), а не во «Входящие» —
    # 14.10 оповещения «терялись» именно так. Чтобы они были на виду, задайте ALERT_EMAIL другим ящиком.
    subject="AXIOM · самопроверка: требует внимания"
    body=$(printf 'Самопроверка AXIOM, %s. Замечания:\n\n' "$(date '+%F %T')"; printf -- '- %s\n' "${problems[@]}";
           printf '\nЧто делать — docs/deploy/prod.md, раздел «Мониторинг».\n')
    echo "$signature $now" > "$STATE"
  else
    subject="AXIOM · самопроверка: всё в норме"
    body="Самопроверка AXIOM, $(date '+%F %T'): все проверки проходят."
  fi
  echo "$(date -Is) $subject: ${problems[*]:-}" >> "$LOG"
  SUBJECT="$subject" BODY="$body" python3 - <<'PY' >> "$LOG" 2>&1
import os, smtplib, ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

env = {}
for line in open(".env", encoding="utf-8"):
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.rstrip("\n").split("=", 1)
        env[k.strip()] = v.split(" #")[0].strip().strip('"').strip("'")
to = env.get("ALERT_EMAIL") or (env.get("ADMIN_EMAILS", "").split(",")[0].strip())
host = env.get("SMTP_HOST")
if not host or not to:
    print("письмо не отправлено: нет SMTP_HOST или адресата")
    raise SystemExit
msg = EmailMessage()
msg["Subject"], msg["To"] = os.environ["SUBJECT"], to
msg["Date"] = formatdate(localtime=True)   # без Date и Message-ID mail.ru прятал оповещения (14.10)
msg["From"] = env.get("MAIL_FROM") or env.get("SMTP_USERNAME")
msg["Message-ID"] = make_msgid(domain=msg["From"].rsplit("@", 1)[-1])
msg.set_content(os.environ["BODY"])
port = int(env.get("SMTP_PORT") or 587)
if port == 465:
    server = smtplib.SMTP_SSL(host, port, timeout=20, context=ssl.create_default_context())
else:
    server = smtplib.SMTP(host, port, timeout=20)
    server.starttls(context=ssl.create_default_context())
with server:
    if env.get("SMTP_USERNAME"):
        server.login(env["SMTP_USERNAME"], env.get("SMTP_PASSWORD", ""))
    server.send_message(msg)
print("письмо отправлено")
PY
fi
