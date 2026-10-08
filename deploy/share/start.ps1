# Поднимает стенд для коллег и туннель cloudflared. Запуск:  powershell -ExecutionPolicy Bypass -File deploy\share\start.ps1
# Печатает публичный адрес. Остановить: stop.ps1. Подробности и ограничения — README.md.
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Here
$State = Join-Path $Here ".state"
New-Item -ItemType Directory -Force $State | Out-Null
$EnvFile = Join-Path $Here ".env.share"

function New-Secret([int]$Bytes) {
    $buf = New-Object byte[] $Bytes
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buf)
    ($buf | ForEach-Object { $_.ToString("x2") }) -join ""
}

docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker не запущен: запустите Docker Desktop и повторите." }
if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) { throw "cloudflared не найден в PATH." }

# Секреты этого стенда — новые, не из вашего рабочего .env (тот лежал в истории git). Создаются один раз.
if (-not (Test-Path $EnvFile)) {
    @(
        "# Secrets of the colleague-testing stack. Do not commit (gitignored).",
        "# Deleting this file generates new secrets, but then also run: stop.ps1 -Wipe (the DB password must match the DB volume).",
        "DB_PASSWORD=$(New-Secret 16)",
        "JWT_SECRET=$(New-Secret 32)",
        "SERVICE_TOKEN=$(New-Secret 24)",
        "# Real LLM instead of canned answers: uncomment all three, put YOUR key and a model your key can use.",
        "# AXIOM_MOCK_LLM=0",
        "# OPENAI_API_KEY=",
        "# AXIOM_LLM_MODEL=",
        "# Only if you do not call OpenAI directly (proxy / other provider):",
        "# OPENAI_BASE_URL="
    ) | Set-Content -Encoding ASCII $EnvFile
    Write-Host "Созданы секреты стенда: $EnvFile"
}

# http2 (TCP 7844), а не QUIC (UDP): UDP в корпоративных и домашних сетях часто режется, и туннель молча не поднимается.
# Прежний туннель, если остался, закрываем: адрес у quick-туннеля каждый раз новый.
$PidFile = Join-Path $State "cloudflared.pid"
if (Test-Path $PidFile) {
    $old = Get-Process -Id ([int](Get-Content $PidFile)) -ErrorAction SilentlyContinue
    if ($old -and $old.ProcessName -like "cloudflared*") { Stop-Process -Id $old.Id -Force }
    Remove-Item $PidFile -Force
}

$ErrLog = Join-Path $State "cloudflared.log"
Remove-Item $ErrLog -ErrorAction SilentlyContinue
$proc = Start-Process cloudflared -ArgumentList @("tunnel", "--no-autoupdate", "--protocol", "http2", "--url", "http://localhost:8088") `
    -RedirectStandardError $ErrLog -RedirectStandardOutput (Join-Path $State "cloudflared.out.log") -WindowStyle Hidden -PassThru
$proc.Id | Set-Content $PidFile

$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    if ($proc.HasExited) { throw "cloudflared завершился сразу. Журнал: $ErrLog" }
    if (Test-Path $ErrLog) {
        $m = Select-String -Path $ErrLog -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
        if ($m) { $url = $m.Matches[0].Value }
    }
}
if (-not $url) { throw "Не дождались адреса туннеля за 60 с. Журнал: $ErrLog" }
# Адрес выдаётся сразу, а соединение с Cloudflare может не установиться — ждём подтверждения.
$registered = $false
for ($i = 0; $i -lt 40 -and -not $registered; $i++) {
    Start-Sleep -Seconds 1
    $registered = [bool](Select-String -Path $ErrLog -Pattern 'Registered tunnel connection' -Quiet)
}
if (-not $registered) { throw "Туннель не соединился с Cloudflare (нужен исходящий TCP 7844). Журнал: $ErrLog" }
$url | Set-Content (Join-Path $State "url.txt")
$env:PUBLIC_URL = $url
Write-Host "Туннель: $url — собираю и запускаю стенд (первая сборка занимает несколько минут)..."

docker compose --env-file $EnvFile up -d --build
if ($LASTEXITCODE -ne 0) { throw "docker compose завершился с ошибкой." }

$ready = $false
for ($i = 0; $i -lt 180 -and -not $ready; $i++) {
    Start-Sleep -Seconds 5
    docker compose --env-file $EnvFile exec -T backend python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=3)" *> $null
    $backendOk = ($LASTEXITCODE -eq 0)
    docker compose --env-file $EnvFile exec -T frontend node -e "fetch('http://127.0.0.1:3000/login').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))" *> $null
    $ready = $backendOk -and ($LASTEXITCODE -eq 0)
}
if (-not $ready) { throw "Стенд не поднялся за 15 минут. Смотрите: docker compose --env-file deploy\share\.env.share logs" }

Write-Host ""
Write-Host "Готово. Адрес для коллег: $url"
Write-Host "Адрес действует, пока работает этот туннель и включён компьютер. Остановить: deploy\share\stop.ps1"
