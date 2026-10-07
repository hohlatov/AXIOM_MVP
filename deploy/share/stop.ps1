# Останавливает туннель и стенд. Данные коллег (БД) сохраняются; -Wipe удаляет их вместе с секретами.
param([switch]$Wipe)
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Here
$State = Join-Path $Here ".state"
$EnvFile = Join-Path $Here ".env.share"

$PidFile = Join-Path $State "cloudflared.pid"
if (Test-Path $PidFile) {
    $p = Get-Process -Id ([int](Get-Content $PidFile)) -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -like "cloudflared*") { Stop-Process -Id $p.Id -Force; Write-Host "Туннель остановлен." }
    Remove-Item $PidFile -Force
}
Remove-Item (Join-Path $State "url.txt") -ErrorAction SilentlyContinue

if (Test-Path $EnvFile) {
    $env:PUBLIC_URL = "http://localhost:8088"
    if ($Wipe) {
        docker compose --env-file $EnvFile down -v
        Remove-Item $EnvFile -Force
        Write-Host "Контейнеры, данные и секреты стенда удалены."
    } else {
        docker compose --env-file $EnvFile down
        Write-Host "Стенд остановлен, данные сохранены."
    }
}
