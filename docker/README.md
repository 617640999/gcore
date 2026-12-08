# Docker 部署包（与 VPS 保持一致）

本目录是 VPS 上 `/opt/gcore-proxy` 的完整副本，用于快速重建。

```
docker/
├── docker-compose.yml
├── sing-box/config.json    # VLESS + WS + TLS + multiplex，监听 33333
├── scripts/gen-cert.sh     # 生成回源自签证书
├── certs/                  # 运行后生成（不提交私钥）
└── xray/config.json        # 旧方案（已停用，仅留档）
```

## 一键部署（在本机执行）

```powershell
.\deploy.ps1
```

等价于：

```bash
ssh -i ssh/id_ed25519_gcore root@192.3.212.253 "mkdir -p /opt/gcore-proxy/sing-box"
scp -i ssh/id_ed25519_gcore -r docker/* root@192.3.212.253:/opt/gcore-proxy/
ssh -i ssh/id_ed25519_gcore root@192.3.212.253 \
  "cd /opt/gcore-proxy && chmod +x scripts/*.sh && ./scripts/gen-cert.sh proxy.lee617.de5.net && docker compose up -d"
```

## 在 VPS 上查看状态

```bash
cd /opt/gcore-proxy
docker compose ps
docker compose logs -f --tail=100
ss -lntp | grep 33333
```

## 重新生成证书

```bash
cd /opt/gcore-proxy
./scripts/gen-cert.sh proxy.lee617.de5.net
docker compose restart
```

> 证书私钥会 chmod 644：sing-box 容器以非 root 用户运行，需要可读。

## 修改 UUID

编辑 `sing-box/config.json` 中 `inbounds[0].users[0].uuid`，同步修改客户端配置，然后：

```bash
docker compose restart
```

## 为什么是 sing-box 而不是 Xray

Mihomo 的 `smux` 是 **sing-mux** 实现，只能与 sing-box / mihomo 服务端的 `multiplex` 互通；它**不兼容** Xray 的 Mux.Cool。为了在 CDN 场景下复用连接、减少重复握手，服务端统一用 sing-box。

## 与 VPS 的一致性校验

改动完本目录后，务必推一份到 VPS，并核对哈希：

```powershell
scp -i ssh/id_ed25519_gcore docker/docker-compose.yml docker/README.md root@192.3.212.253:/opt/gcore-proxy/
scp -i ssh/id_ed25519_gcore docker/sing-box/config.json root@192.3.212.253:/opt/gcore-proxy/sing-box/
scp -i ssh/id_ed25519_gcore docker/scripts/gen-cert.sh root@192.3.212.253:/opt/gcore-proxy/scripts/
ssh -i ssh/id_ed25519_gcore root@192.3.212.253 "cd /opt/gcore-proxy && find . -type f ! -path './certs/*' -exec sha256sum {} \; | sort -k2"
```

本地对应命令：

```powershell
Get-ChildItem -Recurse -File docker | ForEach-Object {
  $_.FullName + '  ' + (Get-FileHash $_.FullName -Algorithm SHA256).Hash
}
```

两边除 `docker/certs/`（本机不保存私钥）外，哈希应完全一致。

