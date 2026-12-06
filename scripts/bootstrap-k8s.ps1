param([string]$Backup)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/minikube-env.ps1"
Set-Location $projectRoot
$freeGiB = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
if ($freeGiB -lt 1.0) { throw ("Only {0:N2} GiB free RAM; wait for image builds/imports to finish before starting storage" -f $freeGiB) }
if (!$Backup) { throw 'Pass an explicit verified backup path; never import an arbitrary latest directory' }
$manifest = Get-Content (Join-Path $Backup 'manifest.json') -Raw | ConvertFrom-Json
if (!$manifest.restore_verified) { throw 'Backup restore proof is missing' }
& ./.venv313/Scripts/python.exe scripts/render-k8s.py
if ($LASTEXITCODE) { throw 'Render failed' }
kubectl apply -f k8s/bootstrap.json
if ($LASTEXITCODE) { throw 'Namespace/RBAC bootstrap failed' }
kubectl apply -f .local/k8s/secrets.json
if ($LASTEXITCODE) { throw 'Secrets bootstrap failed' }
kubectl apply -f k8s/storage.json
if ($LASTEXITCODE) { throw 'Storage bootstrap failed' }
kubectl -n learning-shop rollout status statefulset/postgres --timeout=240s
if ($LASTEXITCODE) { throw 'PostgreSQL unavailable' }
kubectl -n learning-shop rollout status statefulset/rabbit --timeout=240s
if ($LASTEXITCODE) { throw 'RabbitMQ unavailable' }
& ./.venv313/Scripts/python.exe scripts/import-k8s-data.py --backup $Backup
if ($LASTEXITCODE) { throw 'Import verification failed; applications not deployed' }
Write-Output 'Storage ready and verified. Application deployment is performed by Ansible.'
