param([string]$Duration = '60s')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force artifacts | Out-Null
& ./.venv313/Scripts/python.exe -m locust -f locustfile.py --host http://127.0.0.1:18080 --headless --only-summary -u 5 -r 1 -t $Duration --csv artifacts/load --exit-code-on-error 1
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$summary = Import-Csv artifacts/load_stats.csv | Where-Object { $_.Name -eq 'Aggregated' }
if (!$summary -or [int]$summary.'Request Count' -eq 0) { throw 'No HTTP samples: load test is NOT accepted' }
Write-Output ("Last CSV snapshot samples: {0}; failures: {1}; p95 ms: {2}; see console for final totals" -f $summary.'Request Count', $summary.'Failure Count', $summary.'95%')
