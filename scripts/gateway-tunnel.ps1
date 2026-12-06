$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/minikube-env.ps1"
Set-Location $projectRoot
New-Item -ItemType Directory -Force artifacts | Out-Null
$tunnel = Start-Process kubectl -ArgumentList @('-n','learning-shop','port-forward','svc/gateway','--address=127.0.0.1','18080:8000') -WindowStyle Hidden -PassThru -RedirectStandardOutput artifacts/k8s-tunnel.out.log -RedirectStandardError artifacts/k8s-tunnel.err.log
$tunnel.Id | Set-Content .local/gateway-tunnel.pid
for ($attempt=0; $attempt -lt 30; $attempt++) {
    if ($tunnel.HasExited) { throw 'Gateway port-forward exited; inspect artifacts/k8s-tunnel.err.log' }
    try {
        $reply = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:18080/health' -TimeoutSec 2
        if ($reply.StatusCode -eq 200) { Write-Output 'Gateway HTTP health verified'; break }
    } catch { if ($attempt -eq 29) { throw 'Gateway did not become reachable' } }
    Start-Sleep -Seconds 1
}
Write-Output "Gateway tunnel PID $($tunnel.Id), http://127.0.0.1:18080"
