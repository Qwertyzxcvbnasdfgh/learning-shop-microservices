$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/minikube-env.ps1"
Set-Location $projectRoot
$freeGiB = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
Write-Output ("Free RAM before Minikube: {0:N2} GiB" -f $freeGiB)
$existingNode = docker ps -a --filter 'name=^/learning-shop-minikube$' --format '{{.Names}}'
if (!$existingNode -and $freeGiB -lt 1.5) { throw 'Need >=1.5 GiB host headroom for initial 2 GiB cluster; no system changes performed' }
if ($existingNode -and $freeGiB -lt 0.5) { throw 'Need >=0.5 GiB host headroom to resume the already-tested existing cluster' }
& $Minikube start -p $Profile --driver=docker --container-runtime=containerd --cpus=2 --memory=2048 --kubernetes-version=v1.36.1 --apiserver-names=learning-shop-minikube --wait=all --wait-timeout=5m
if ($LASTEXITCODE) { Write-Warning 'start returned nonzero; verifying actual API/node/addon readiness before deciding' }
& $Minikube status -p $Profile
kubectl cluster-info
kubectl wait --for=condition=Ready nodes --all --timeout=180s
if ($LASTEXITCODE) { throw 'Node not ready' }
kubectl -n kube-system wait --for=condition=Ready pods --all --timeout=180s
if ($LASTEXITCODE) { throw 'System Pods/addons not ready' }
