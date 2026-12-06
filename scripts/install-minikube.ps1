$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force .tools | Out-Null
$ProgressPreference = 'SilentlyContinue'
$release = Invoke-RestMethod -Uri 'https://api.github.com/repos/kubernetes/minikube/releases/latest'
$asset = $release.assets | Where-Object { $_.name -eq 'minikube-windows-amd64.exe' }
$checksum = $release.assets | Where-Object { $_.name -eq 'minikube-windows-amd64.exe.sha256' }
if (!$asset -or !$checksum) { throw 'Official release/checksum not found' }
if (!(Test-Path .tools/minikube.exe)) { Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile .tools/minikube.exe }
$rawChecksum = (Invoke-WebRequest -UseBasicParsing -Uri $checksum.browser_download_url).Content
if ($rawChecksum -is [byte[]]) { $rawChecksum = [Text.Encoding]::UTF8.GetString($rawChecksum) }
$expected = ([string]$rawChecksum).Trim().Split(' ')[0]
$actual = (Get-FileHash .tools/minikube.exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $expected.ToLowerInvariant()) { throw 'Minikube checksum mismatch; do not execute binary' }
@{ version=$release.tag_name; sha256=$actual; source=$asset.browser_download_url } | ConvertTo-Json | Set-Content .tools/minikube-source.json
& ./.tools/minikube.exe version
if ($LASTEXITCODE) { throw 'Minikube did not run' }
