$ErrorActionPreference = 'Stop'
$freeGiB = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
$kind = Get-Command kind -ErrorAction SilentlyContinue
$kubectl = Get-Command kubectl -ErrorAction SilentlyContinue
Write-Output ("Free Windows RAM: {0:N2} GiB; kind available: {1}; kubectl available: {2}" -f $freeGiB, [bool]$kind, [bool]$kubectl)
if ($freeGiB -lt 4 -or !$kind -or !$kubectl) {
    Write-Output 'SKIP kind: need >=4 GiB free RAM and existing kind/kubectl. No system installation or cluster creation performed.'
    exit 0
}
Write-Output 'Preconditions met. Stop Compose/monitoring before deploying the optional cluster; see docs/KUBERNETES.md.'
