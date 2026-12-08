param(
    [string]$Server = "192.3.212.253",
    [string]$User = "root",
    [string]$Key = (Join-Path $PSScriptRoot "ssh\id_ed25519_gcore"),
    [string]$RemoteDir = "/opt/gcore-proxy",
    [string]$Domain = "proxy.lee617.de5.net"
)

$ErrorActionPreference = "Stop"
$SshTarget = "$User@$Server"
$SshOpts = @("-i", $Key, "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=15")

Write-Host "==> 准备远程目录 $RemoteDir"
ssh @SshOpts $SshTarget "mkdir -p $RemoteDir/certs $RemoteDir/sing-box $RemoteDir/scripts $RemoteDir/speedtest"

Write-Host "==> 上传 docker 配置"
scp @SshOpts -r (Join-Path $PSScriptRoot "docker\*") "${SshTarget}:$RemoteDir/"

Write-Host "==> 生成证书并启动容器"
$remoteCmd = @"
cd $RemoteDir
chmod +x scripts/*.sh
if [ ! -f certs/fullchain.pem ] || [ ! -f certs/privkey.pem ]; then
  ./scripts/gen-cert.sh $Domain
fi
docker compose pull
docker compose up -d --build
docker compose ps
"@
ssh @SshOpts $SshTarget $remoteCmd
