# Docker 部署包（与 VPS 保持一致）

本目录是 VPS 上 `/opt/gcore-proxy` 的完整副本，用于快速重建。

```
docker/
├── docker-compose.yml
├── sing-box/config.json    # VLESS + WS + TLS + multiplex，监听 33333（不改动）
├── speedtest/
│   ├── Dockerfile          # Python 3.12，无第三方依赖
│   └── server.py           # 流式随机二进制测速服务
├── scripts/gen-cert.sh     # 生成回源自签证书
└── certs/                  # 运行后生成（不提交私钥）
```

## 架构

代理链路保持不变：

```text
Mihomo → Gcore CDN proxy.lee617.de5.net → 192.3.212.253:33333 → sing-box
```

测速链路独立走另一个域名和端口，不经过 Clash：

```text
本机 Python client → Gcore CDN speed.lee617.de5.net
                   → HTTP 回源 192.3.212.253:33334
                   → speedtest 容器
```

> 采用域名分流，不加 Nginx，也不改 sing-box 现有配置。

## 一键部署（在本机执行）

```powershell
.\deploy.ps1
```

等价于：

```bash
ssh -i ssh/id_ed25519_gcore root@192.3.212.253 "mkdir -p /opt/gcore-proxy/sing-box /opt/gcore-proxy/speedtest /opt/gcore-proxy/scripts"
scp -i ssh/id_ed25519_gcore -r docker/* root@192.3.212.253:/opt/gcore-proxy/
ssh -i ssh/id_ed25519_gcore root@192.3.212.253 \
  "cd /opt/gcore-proxy && chmod +x scripts/*.sh && ./scripts/gen-cert.sh proxy.lee617.de5.net && docker compose up -d --build"
```

## VPS 上查看状态

```bash
cd /opt/gcore-proxy
docker compose ps
docker compose logs -f --tail=100 speedtest
ss -lntp | grep -E '33333|33334'
curl http://127.0.0.1:33334/healthz
curl -o /dev/null -w '%{http_code} %{size_download}\n' 'http://127.0.0.1:33334/speedtest/binary?size=1'
```

如果 VPS 启用了防火墙，放行新增回源端口：

```bash
ufw allow 33334/tcp comment 'gcore speedtest origin'
```

## Gcore 侧需要新增的配置

| 项目 | 建议值 |
| --- | --- |
| CDN 资源域名 | `speed.lee617.de5.net` |
| 源站 | `192.3.212.253:33334` |
| 回源协议 | `HTTP`（测速服务本身是纯 HTTP，TLS 由 Gcore 边缘终止） |
| CDN 缓存 | `Do not cache`，至少对 `^/speedtest/` 关闭缓存 |
| WebSockets | 关闭（测速不需要） |
| 边缘证书 | Let's Encrypt，绑定 `speed.lee617.de5.net` |
| DNSHE | `speed` CNAME → `cl-glc008a18e.gcdn.co` |

服务端已返回 `Cache-Control: no-store`；Gcore 官方说明该响应会返回 `cache: BYPASS`。仍建议在 CDN 资源里显式关闭缓存，避免测到边缘缓存而不是 VPS 回源带宽。

验证是否真的回源：

```bash
curl -sSI 'https://speed.lee617.de5.net/speedtest/binary?size=1' | grep -i '^cache'
```

期望看到 `cache: BYPASS`；如果是 `HIT`，说明 CDN 缓存规则没生效。

## 使用 Python 客户端测速

在仓库根目录执行：

```powershell
python client/speedtest_client.py --url https://speed.lee617.de5.net --size 100
```

输出包括连接建立耗时、HTTP 延迟、TTFB、下载耗时和下载速度。客户端使用 `http.client`，不会读取系统或环境变量代理，适合“无 Clash”直连测试。

JSON 输出：

```powershell
python client/speedtest_client.py --size 100 --json
```

## 重新生成代理回源证书

```bash
cd /opt/gcore-proxy
./scripts/gen-cert.sh proxy.lee617.de5.net
docker compose restart sing-box
```

> 证书私钥会 chmod 644：sing-box 容器以非 root 用户运行，需要可读。

## 修改 UUID

编辑 `sing-box/config.json` 中 `inbounds[0].users[0].uuid`，同步修改客户端配置，然后：

```bash
docker compose restart sing-box
```

## 为什么是 sing-box 而不是 Xray

Mihomo 的 `smux` 是 **sing-mux** 实现，只能与 sing-box / mihomo 服务端的 `multiplex` 互通；它**不兼容** Xray 的 Mux.Cool。为了在 CDN 场景下复用连接、减少重复握手，服务端统一用 sing-box。

## 与 VPS 的一致性校验

改动完本目录后，务必推一份到 VPS，并核对哈希：

```powershell
scp -i ssh/id_ed25519_gcore docker/docker-compose.yml docker/README.md root@192.3.212.253:/opt/gcore-proxy/
scp -i ssh/id_ed25519_gcore docker/sing-box/config.json root@192.3.212.253:/opt/gcore-proxy/sing-box/
scp -i ssh/id_ed25519_gcore docker/scripts/gen-cert.sh root@192.3.212.253:/opt/gcore-proxy/scripts/
scp -i ssh/id_ed25519_gcore docker/speedtest/Dockerfile docker/speedtest/server.py root@192.3.212.253:/opt/gcore-proxy/speedtest/
ssh -i ssh/id_ed25519_gcore root@192.3.212.253 "cd /opt/gcore-proxy && find . -type f ! -path './certs/*' -exec sha256sum {} \; | sort -k2"
```

本地对应命令：

```powershell
Get-ChildItem -Recurse -File docker | ForEach-Object {
  $_.FullName + '  ' + (Get-FileHash $_.FullName -Algorithm SHA256).Hash
}
```

两边除 `docker/certs/`（本机不保存私钥）外，哈希应完全一致。
