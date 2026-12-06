param([switch]$Deploy)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
# Windows PowerShell 5.1 can wrap native stderr in ErrorRecord when output is
# redirected. Docker writes normal progress there; only its exit code is failure.
function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    & $Executable @Arguments
    $nativeExitCode = $LASTEXITCODE
    if ($nativeExitCode -ne 0) { throw "$Executable exited with code $nativeExitCode" }
}
$python = './.venv313/Scripts/python.exe'
Invoke-Checked $python @('-m', 'pip', 'check')
Invoke-Checked $python @('-m', 'pytest', '-q')
Invoke-Checked $python @('-m', 'compileall', '-q', 'shop', 'scripts', 'tests', 'alembic')
Invoke-Checked docker @('compose', 'config', '--quiet')
Invoke-Checked docker @('compose', '-f', 'compose.yaml', '-f', 'compose.postgres.yaml', '-f', 'compose.monitoring.yaml', '--profile', 'monitoring', 'config', '--quiet')
if ($Deploy) {
    Invoke-Checked docker @('compose', 'build', 'users')
    Invoke-Checked docker @('compose', '-f', 'compose.yaml', '-f', 'compose.postgres.yaml', 'up', '-d', '--no-build', '--wait', '--wait-timeout', '180')
    $env:SHOP_URL = 'http://127.0.0.1:18080'
    Invoke-Checked $python @('scripts/e2e.py')
}
exit 0
