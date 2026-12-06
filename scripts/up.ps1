$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Docker Engine недоступен. Запустите Docker Desktop и повторите.' }
$running = @(docker ps --format '{{.Names}}')
$conflicts = @($running | Where-Object { $_ -match '(?i)minikube|jenkins' })
if ($conflicts.Count -gt 0) {
    throw "Остановите отдельный стенд Minikube/Jenkins перед Compose: $($conflicts -join ', ')"
}
$port = Get-NetTCPConnection -LocalPort 18080 -State Listen -ErrorAction SilentlyContinue
if ($port) { throw 'Порт 18080 занят (возможно, Minikube tunnel). Освободите его перед запуском.' }
$freeRamGiB = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
if ($freeRamGiB -lt 3) {
    throw ('Свободно только {0:N2} GiB RAM; для полного Compose-стека нужно не менее 3 GiB свободной памяти. Закройте другие ресурсоёмкие приложения и повторите.' -f $freeRamGiB)
}

if (-not (Test-Path -LiteralPath '.env')) {
    & (Join-Path $PSScriptRoot 'init-env.ps1')
}

docker compose -f compose.yaml -f compose.monitoring.yaml --profile monitoring up -d --build --wait --wait-timeout 240
if ($LASTEXITCODE -ne 0) { throw 'Compose не смог запустить сервисы; проверьте docker compose ps и logs.' }
Write-Output 'Магазин:    http://127.0.0.1:18080/docs'
Write-Output 'Grafana:    http://127.0.0.1:3000'
Write-Output 'Prometheus: http://127.0.0.1:9090'
Write-Output 'Smoke:      .\.venv313\Scripts\python.exe scripts\smoke.py'
