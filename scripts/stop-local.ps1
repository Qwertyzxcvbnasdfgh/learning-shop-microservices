$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (!(Test-Path artifacts/local.pid)) { Write-Output 'No recorded launcher'; exit 0 }
$launcherId = [int](Get-Content artifacts/local.pid)
$launcher = Get-CimInstance Win32_Process -Filter "ProcessId=$launcherId"
if (!$launcher -or $launcher.CommandLine -notlike '*scripts/run-local.ps1*') {
    Write-Output 'Recorded launcher absent or PID reused; nothing stopped'; exit 0
}
$children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$launcherId"
foreach ($child in $children) {
    if ($child.CommandLine -like '*uvicorn shop.app:create_app*') {
        Stop-Process -Id $child.ProcessId
    }
}
Stop-Process -Id $launcherId -ErrorAction SilentlyContinue
Write-Output 'Stopped verified local launcher and its uvicorn child.'
