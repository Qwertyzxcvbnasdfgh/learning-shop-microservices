$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force artifacts | Out-Null
$process = Start-Process powershell.exe -ArgumentList @('-NoProfile', '-File', 'scripts/run-local.ps1') -WindowStyle Hidden -PassThru -RedirectStandardOutput 'artifacts/local.out.log' -RedirectStandardError 'artifacts/local.err.log'
$process.Id | Set-Content artifacts/local.pid
Write-Output "Local launcher PID: $($process.Id); logs: artifacts/local.*.log"
