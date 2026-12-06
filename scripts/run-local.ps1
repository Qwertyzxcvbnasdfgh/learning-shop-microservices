$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (!(Test-Path '.env')) { & "$PSScriptRoot/init-env.ps1" }
foreach ($line in Get-Content '.env') {
    if ($line -match '^([A-Z_]+)=(.+)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process') }
}
$env:SERVICE = 'monolith'
$env:DATABASE_URL = 'sqlite:///./shop.db'
$env:AUTO_CREATE = '1'
& ./.venv313/Scripts/python.exe -m uvicorn shop.app:create_app --factory --host 127.0.0.1 --port 8000
exit $LASTEXITCODE
