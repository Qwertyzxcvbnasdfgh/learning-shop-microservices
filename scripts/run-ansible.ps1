param([ValidateSet('preflight','deploy')][string]$Playbook = 'deploy', [string]$Image = 'learning-shop:k8s-secure')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$kubeconfig = Join-Path (Get-Location) '.local/ci/kubeconfig'
if ($Playbook -eq 'deploy' -and !(Test-Path $kubeconfig)) { throw 'Run prepare-ci.py with the operator kubeconfig first' }
$dockerArguments = @('run','--rm','--memory','320m','--cpus','1', '--mount', "type=bind,source=$((Get-Location).Path),target=/workspace,readonly", '-e', "SHOP_IMAGE=$Image")
if (Test-Path $kubeconfig) {
    $nodeNetworks = docker inspect learning-shop-minikube --format '{{json .NetworkSettings.Networks}}' | ConvertFrom-Json
    if ($LASTEXITCODE) { throw 'Minikube node unavailable' }
    $networkNames = @($nodeNetworks.PSObject.Properties.Name)
    if ($networkNames.Count -ne 1) { throw 'Expected exactly one Minikube node network' }
    $dockerArguments += @('--network',$networkNames[0],'--mount', "type=bind,source=$kubeconfig,target=/run/kubeconfig,readonly", '-e','KUBECONFIG=/run/kubeconfig')
}
$dockerArguments += @('learning-shop-automation:local','ansible-playbook',"ansible/playbooks/$Playbook.yml")
$ErrorActionPreference = 'Continue'
& docker @dockerArguments
$ansibleExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($ansibleExit) { throw "Ansible $Playbook failed (exit $ansibleExit)" }
