$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function New-LocalSecret {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes)).Replace('-', '').ToLowerInvariant()
}
$lines = @()
if (Test-Path -LiteralPath '.env') { $lines = @(Get-Content '.env') }
foreach ($name in @('INTERNAL_KEY','ADMIN_KEY','DB_PASSWORD','USERS_DB_PASSWORD','CATALOG_DB_PASSWORD','ORDERS_DB_PASSWORD','PAYMENTS_DB_PASSWORD','RABBIT_PASSWORD')) {
    if (!($lines | Where-Object { $_ -match "^$name=" })) { $lines += "$name=$(New-LocalSecret)" }
}
[IO.File]::WriteAllLines((Join-Path (Get-Location) '.env'), $lines, (New-Object Text.UTF8Encoding($false)))
Write-Output 'Local .env ready; existing values preserved, missing secrets generated; values not printed.'
