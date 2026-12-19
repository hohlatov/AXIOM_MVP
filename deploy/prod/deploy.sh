#!/usr/bin/env bash
# Выкладка на сервер (docs/deploy/prod.md). Запуск из корня репозитория (Git Bash / Linux / macOS):
#
#   deploy/prod/deploy.sh sal1ver@176.123.160.47 http://176.123.160.47
#   deploy/prod/deploy.sh sal1ver@176.123.160.47 https://axiom.example.ru      # когда появится домен
#
# Что делает: собирает образы локально (на сервере с 10 % процессора это шло бы десятки минут), передаёт на
# сервер только изменившиеся, кладёт compose и Caddyfile, при первом запуске создаёт на сервере .env с новыми
# секретами (ключ модели берёт из локального .env, нигде не печатая), запускает и ждёт /health.
set -euo pipefail

HOST="${1:?укажите пользователь@сервер}"
PUBLIC_URL="${2:?укажите адрес сайта, например http://176.123.160.47}"
KEY="${SSH_KEY:-$HOME/.ssh/axiom_deploy}"
SSH=(ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=40 -o ServerAliveInterval=30 "$HOST")
REMOTE_DIR=axiom
TAG="$(git rev-parse --short HEAD)$(git diff --quiet HEAD -- axiom-backend axiom-ai axiom-frontend || echo -dirty)"

case "$PUBLIC_URL" in
  https://*) SITE_ADDRESS="${PUBLIC_URL#https://}" ;;   # домен → Caddy сам получит сертификат
  http://*)  SITE_ADDRESS=":80" ;;                     # по IP — без HTTPS
  *) echo "адрес должен начинаться с http:// или https://"; exit 1 ;;
esac

echo "== сборка образов, тег $TAG"
# Сервер — linux/amd64; без --platform на Mac с Apple Silicon соберутся arm64-образы, и контейнеры не стартуют (30.10)
PLATFORM=(--platform linux/amd64)
# Образ с тегом этого коммита уже собран (например, через прокси) — берём его; «-dirty» всегда собираем заново.
build() {
  local name="$1"; shift
  if [[ "$TAG" != *-dirty ]] && docker image inspect "$name:$TAG" >/dev/null 2>&1; then echo "  $name:$TAG уже собран"; return; fi
  docker build -q "${PLATFORM[@]}" "$@" -t "$name:$TAG" "$name"
}
build axiom-backend
build axiom-ai
build axiom-frontend --build-arg NEXT_PUBLIC_API_URL=      # API на том же адресе

# Передача кусками по 100 МБ с повтором: один поток в 2 ГБ рвётся на медленном канале (10.10 — оборвался на
# середине образа ИИ). Уже переданные куски при повторном запуске не отправляются; на сервере сверяется sha256.
CHUNK_DIR="${TMPDIR:-/tmp}/axiom-deploy"
send_image() {
  local name="$1" file="$CHUNK_DIR/$1-$TAG.tar.gz" remote="$REMOTE_DIR/incoming/$1-$TAG"
  mkdir -p "$CHUNK_DIR"
  if [ ! -f "$file" ]; then
    # Только недостающие слои: docker save даёт OCI-архив со слоями по sha256; слои, которые уже лежат в хранилище
    # containerd на сервере, из архива убираем — сервер подставит их сам. Правка кода — мегабайты, а не гигабайт.
    local work="$CHUNK_DIR/$name-$TAG.oci"
    rm -rf "$work" && mkdir -p "$work"
    docker save "$name:$TAG" | tar -x -C "$work"
    "${SSH[@]}" "sudo ls /var/lib/containerd/io.containerd.content.v1.content/blobs/sha256 2>/dev/null" > "$work.remote" || true
    : > "$work/axiom-reuse.txt"
    while read -r digest; do
      if [ -f "$work/blobs/sha256/$digest" ] && [ "$(wc -c < "$work/blobs/sha256/$digest" | tr -d " ")" -gt 1048576 ]; then
        rm "$work/blobs/sha256/$digest"
        echo "$digest" >> "$work/axiom-reuse.txt"
      fi
    done < "$work.remote"
    echo "  слоёв уже на сервере: $(wc -l < "$work/axiom-reuse.txt"), передаю $(du -sm "$work" | cut -f1) МБ до сжатия"
    COPYFILE_DISABLE=1 tar -c --exclude='._*' -C "$work" . | gzip -1 > "$file.tmp" && mv "$file.tmp" "$file"
    rm -rf "$work" "$work.remote"
  fi
  local sum; sum="$(sha256sum "$file" | cut -d' ' -f1)"
  rm -f "$CHUNK_DIR/$name-$TAG.part."*
  split -b 100M -d -a 3 "$file" "$CHUNK_DIR/$name-$TAG.part."
  local parts=("$CHUNK_DIR/$name-$TAG.part."*) i=0
  "${SSH[@]}" "mkdir -p $remote"
  for part in "${parts[@]}"; do
    i=$((i + 1))
    local base size; base="$(basename "$part")"; size="$(wc -c < "$part" | tr -d " ")"   # не stat -c: в macOS его нет
    if [ "$("${SSH[@]}" "stat -c %s $remote/$base 2>/dev/null || echo 0")" = "$size" ]; then
      continue   # кусок уже на сервере
    fi
    for attempt in 1 2 3 4 5; do
      if "${SSH[@]}" "cat > $remote/$base.tmp && mv $remote/$base.tmp $remote/$base" < "$part"; then break; fi
      echo "  кусок $i: обрыв, повтор $attempt"; sleep 10
      [ "$attempt" = 5 ] && { echo "  не удалось передать кусок $i — запустите deploy.sh ещё раз, переданное сохранится"; exit 1; }
    done
    echo "  $name: $i из ${#parts[@]} кусков ($(awk -v i=$i -v n=${#parts[@]} 'BEGIN{printf "%.0f", 100*i/n}') %)"
  done
  # На сервере: проверить сумму, распаковать, вернуть переиспользуемые слои из хранилища containerd, загрузить.
  "${SSH[@]}" "set -e; cd $remote && cat $name-$TAG.part.* > image.tar.gz && echo '$sum  image.tar.gz' | sha256sum -c --quiet \
    && mkdir -p oci && tar -xzf image.tar.gz -C oci \
    && while read -r d; do [ -n \"\$d\" ] && sudo cat /var/lib/containerd/io.containerd.content.v1.content/blobs/sha256/\$d > oci/blobs/sha256/\$d; done < oci/axiom-reuse.txt \
    && rm oci/axiom-reuse.txt && tar -c -C oci . | docker load -q && cd .. && rm -rf $name-$TAG" \
    || { echo "  $name: контрольная сумма не сошлась или загрузка не удалась"; exit 1; }
  rm -f "$file" "$CHUNK_DIR/$name-$TAG.part."*
}

# Сборка на сервере: передаётся только исходный код (~10 МБ), а тяжёлые зависимости (PyTorch, модель ~1 ГБ) сервер
# качает сам по каналу дата-центра — на медленном домашнем канале (13.10 — 60 КБ/с) это часы против минут.
# Сборка идёт в фоне через nohup: обрыв SSH её не прерывает. По умолчанию так собирается образ ИИ.
REMOTE_BUILD="${REMOTE_BUILD:-axiom-ai}"
build_on_server() {
  local name="$1" dir="${1#axiom-}"; dir="axiom-$dir"
  echo "$name: собираю на сервере (передаю исходный код)…"
  # COPYFILE_DISABLE и ._*: tar на macOS кладёт к файлам с атрибутами копии «._имя» (AppleDouble). В образ ИИ они
  # попали как ._*.json, и сервис падал при чтении базы знаний (02.11)
  COPYFILE_DISABLE=1 tar -c --exclude='__pycache__' --exclude='.pytest_cache' --exclude='.env' --exclude='._*' "$dir" | gzip -1 \
    | "${SSH[@]}" "rm -rf $REMOTE_DIR/build/$dir && mkdir -p $REMOTE_DIR/build && tar -xz -C $REMOTE_DIR/build"
  # cd отдельной командой: в «cd … && nohup … &» в фон уходит вся цепочка, и PID-файл писался в домашнюю папку
  "${SSH[@]}" "cd $REMOTE_DIR/build || exit 1; nohup docker build -q -t $name:$TAG $dir > $name-$TAG.log 2>&1 & echo \$! > $name-$TAG.pid"
  for i in $(seq 1 180); do   # до 90 минут
    sleep 30
    if "${SSH[@]}" "docker image inspect $name:$TAG >/dev/null 2>&1"; then echo "  $name: собран"; return 0; fi
    if ! "${SSH[@]}" "kill -0 \$(cat $REMOTE_DIR/build/$name-$TAG.pid) 2>/dev/null"; then
      echo "  $name: сборка на сервере упала:"; "${SSH[@]}" "tail -20 $REMOTE_DIR/build/$name-$TAG.log"; exit 1
    fi
    [ $((i % 10)) = 0 ] && echo "  $name: собирается ($((i / 2)) мин)…"
  done
  echo "  $name: сборка не уложилась в 90 минут"; exit 1
}

echo "== передача изменившихся образов"
# Диск сервера 30 ГБ: 10.11 загрузка образа упала на «No space left on device» (кеш сборки ИИ разросся до 9,5 ГБ).
# Меньше 5 ГБ свободно — не начинаем: распаковка образа требует места, а без него может встать и база.
FREE_GB=$("${SSH[@]}" "df -BG --output=avail / | tail -1 | tr -dc 0-9")
if [ "${FREE_GB:-0}" -lt 5 ]; then
  echo "на сервере свободно ${FREE_GB} ГБ, нужно не меньше 5: освободите место (docker builder prune, docker image prune)"; exit 1
fi
for name in axiom-backend axiom-ai axiom-frontend; do
  if "${SSH[@]}" "docker image inspect $name:$TAG >/dev/null 2>&1"; then
    echo "$name: уже на сервере"
  elif [[ " $REMOTE_BUILD " == *" $name "* ]]; then
    build_on_server "$name"
  else
    echo "$name: передаю ($(docker image inspect --format '{{.Size}}' "$name:$TAG" | awk '{printf "%.1f ГБ", $1/1e9}') сжатым)…"
    send_image "$name"
  fi
done

echo "== файлы конфигурации"
"${SSH[@]}" "mkdir -p $REMOTE_DIR/backups"
# Переадресация www.домен → домен (импортируется Caddyfile); по IP — только комментарий
case "$PUBLIC_URL" in
  https://*) printf 'www.%s {
	redir https://%s{uri} permanent
}
' "$SITE_ADDRESS" "$SITE_ADDRESS" ;;
  *) echo "# сайт по IP — переадресации www нет" ;;
esac | "${SSH[@]}" "cat > $REMOTE_DIR/sites.caddy"
for f in docker-compose.yml Caddyfile backup.sh selfcheck.sh restore-check.sh; do
  "${SSH[@]}" "cat > $REMOTE_DIR/$f" < "deploy/prod/$f"
done
"${SSH[@]}" "chmod +x $REMOTE_DIR/backup.sh $REMOTE_DIR/selfcheck.sh $REMOTE_DIR/restore-check.sh"

echo "== .env на сервере"
if "${SSH[@]}" "test -f $REMOTE_DIR/.env"; then
  echo "уже есть — секреты не трогаю, обновляю адрес и тег"
else
  # Ключ модели и её настройки — из локального .env, через stdin (в аргументах команды их видно в ps).
  grep -E '^(OPENAI_API_KEY|OPENAI_BASE_URL|AXIOM_LLM_MODEL|AXIOM_MOCK_LLM|OGE_AI_GRADING_ENABLED)=' .env \
    | "${SSH[@]}" "umask 077 && cat > $REMOTE_DIR/.env && {
        echo DB_PASSWORD=\$(openssl rand -hex 24)
        echo JWT_SECRET=\$(openssl rand -hex 32)
        echo SERVICE_TOKEN=\$(openssl rand -hex 32)
        echo AI_SERVICE_MOCK=false
      } >> $REMOTE_DIR/.env"
  echo "создан с новыми секретами"
fi
# Ключ подписи практики по шагам добавлен позже остальных секретов: создать, если его ещё нет. Не перевыпускать —
# в подписанных им квитанциях хранится прогресс учеников.
"${SSH[@]}" "grep -q '^PRACTICE_SIGNING_KEY=' $REMOTE_DIR/.env || echo PRACTICE_SIGNING_KEY=\$(openssl rand -hex 32) >> $REMOTE_DIR/.env"
"${SSH[@]}" "cd $REMOTE_DIR && sed -i '/^PUBLIC_URL=/d;/^SITE_ADDRESS=/d;/^TAG=/d' .env && printf 'PUBLIC_URL=%s\nSITE_ADDRESS=%s\nTAG=%s\n' '$PUBLIC_URL' '$SITE_ADDRESS' '$TAG' >> .env"

echo "== запуск"
"${SSH[@]}" "cd $REMOTE_DIR && docker compose up -d --remove-orphans"
echo -n "жду /health"
for i in $(seq 1 60); do
  if "${SSH[@]}" "curl -fsS http://localhost/health >/dev/null 2>&1"; then echo " — ок"; break; fi
  echo -n "."; sleep 10
  if [ "$i" = 60 ]; then echo " — не дождался, смотрите: docker compose logs backend"; exit 1; fi
done

echo "== ежедневный бэкап (cron, 03:30), самопроверка (каждые 10 мин) и уборка старых образов"
"${SSH[@]}" "(crontab -l 2>/dev/null | grep -v -e axiom/backup.sh -e axiom/selfcheck.sh; echo '30 3 * * * \$HOME/$REMOTE_DIR/backup.sh >> \$HOME/$REMOTE_DIR/backups/backup.log 2>&1'; echo '*/10 * * * * \$HOME/$REMOTE_DIR/selfcheck.sh >/dev/null 2>&1') | crontab -"
# Все образы, не занятые запущенными контейнерами: прошлые версии копятся по 1–5 ГБ на диске 30 ГБ (13.10 — 73 %).
# Откат — повторная выкладка нужного коммита: слои передаются только недостающие. Кеш сборки ИИ — за последние 3 дня
# (ускоряет следующую сборку); старше — удаляем, иначе он копит гигабайты (10.11 — 9,5 ГБ).
"${SSH[@]}" "docker image prune -a -f >/dev/null; docker builder prune -f --filter until=72h >/dev/null; rm -rf $REMOTE_DIR/incoming"
echo "готово: $PUBLIC_URL (тег $TAG)"
