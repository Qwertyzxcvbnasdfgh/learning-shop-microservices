$projectRoot = Split-Path $PSScriptRoot -Parent
$env:MINIKUBE_HOME = Join-Path $projectRoot '.local/minikube'
$env:KUBECONFIG = Join-Path $projectRoot '.local/kubeconfig-admin'
$script:Minikube = Join-Path $projectRoot '.tools/minikube.exe'
$script:Profile = 'learning-shop-minikube'
