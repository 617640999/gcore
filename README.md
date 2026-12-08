# Gcore CDN 中转洛杉矶 VPS 代理（Mihomo/Clash Verge）

## 1. 目标

国内家宽（Clash Verge + Mihomo v1.19.32）访问互联网时，经 **Gcore CDN** 中转，回源到洛杉矶 VPS 的代理服务，改善晚高峰国际链路质量。

```
[Clash Verge / Mihomo]
    │  VLESS over WebSocket over TLS :443
    │  + smux（sing-mux，多路复用，连接池 4 条）
    │  SNI/Host = 代理域名（Gcore 边缘证书）
    ▼
[Gcore CDN 边缘节点]  ← 免费 SSL 证书（Let's Encrypt）
    │  HTTPS 回源到 192.3.212.253:33333
    │  Host/SNI = 代理域名，回源证书校验关闭
    │  WebSockets 开启，读超时 120s
    ▼
[VPS 192.3.212.253:33333]
    │  sing-box 1.14.8：VLESS + WS + TLS + multiplex（自签证书）
    ▼
[互联网]
```

独立的 HTTP 测速链路（不经过 Clash，也不改动代理链路）：

```
[本机 Python client]
    │  HTTPS GET /speedtest/binary?size=100
    ▼
[Gcore CDN speed.lee617.de5.net]  ← 新 CDN 资源，边缘证书 Let's Encrypt
    │  HTTP 回源到 192.3.212.253:33334（禁止缓存）
    ▼
[VPS 192.3.212.253:33334]
    │  Python speedtest 容器：流式生成随机二进制
    ▼
[客户端统计 TTFB / 延迟 / 下载速度]
```

## 2. 关键约束

- VPS：`192.3.212.253`（洛杉矶）。
- 域名：`lee617.de5.net`（DNSHE 注册），NS 托管在 **Gcore DNS** 解析。
- 代理服务端口：**33333**（禁止改动 VPS 上已有端口）。
- Gcore 代理回源端口：**33333**。
- 测速服务回源端口：**33334**（新增，仅 Gcore 测速域名回源使用）。
- 测速域名：`speed.lee617.de5.net`（新建 CDN 资源，不与代理域名混用）。
- Gcore 边缘使用免费 SSL；Gcore → VPS 回源段需要单独配置 SSL。
- 客户端：Clash Verge + Mihomo `v1.19.32`。
- 工作方式：每次工作更新本 README；每次变更用 git 提交，便于回滚。

## 3. 方案选型

| 环节 | 选型 | 原因 |
| --- | --- | --- |
| 隧道协议 | VLESS + WebSocket + TLS + **multiplex** | 可穿透 CDN（CDN 只转发 HTTP/WS）；mux 让多条 TCP 流复用同一条 WS 连接，减少重复 TLS/WS 握手 |
| 服务端 | **sing-box 1.14.8**（Docker Compose 部署） | Mihomo 的 `smux` 是 sing-mux 实现，**与 Xray Mux.Cool 不兼容**；sing-box 的 `multiplex` 与 Mihomo `smux` 可直接互通 |
| CDN | Gcore CDN | 已在用，支持 WebSocket 与免费 Let's Encrypt 证书 |
| 回源 SSL | 自签证书 + 关闭回源证书校验（`proxy_ssl_enabled=false`） | 无需为回源单独签发证书；边缘证书仍是可信免费证书 |
| DNS | DNSHE（`de5.net` 的 NS 指向 `a/b.ns.dnshe.org`） | `proxy` 子域 CNAME 到 Gcore 账号边缘 CNAME `cl-glc008a18e.gcdn.co` |

### 3.1 为什么用 mux / 连接复用

- 免费 CDN 的瓶颈之一是新建连接：每次 TCP/TLS/WS 握手都要经边缘节点再回源，RTT 被放大。
- Mihomo `smux`（sing-mux）把多条逻辑流复用进少量底层连接，`max-connections: 4` 表示最多 4 条底层连接，`min-streams: 4` 表示每条连接至少复用 4 条流后再开新连接。
- 服务端 sing-box 的 `multiplex.enabled = true` 即可接收这类流。
- 注意：mux 下 UDP（QUIC）仍按 `only-tcp: false` 复用；若遇到 UDP 异常，可改 `only-tcp: true` 让 UDP 走独立连接。
- WebSocket 读超时 `120s`：smux 空闲时可能被 CDN 断开，客户端会自动重建底层连接，属于可接受代价。

### 3.2 实测对比（国内家宽 → Gcore → 洛杉矶）

用 Clash Verge 自带的 `verge-mihomo` 核心、同一份配置，仅切换 `smux.enabled`，连续发 10 个小的 HTTPS 请求（`https://api.ipify.org`）：

| 配置 | 10 次总耗时 | 平均 |
| --- | --- | --- |
| 开启 smux（max-connections 4 / min-streams 4） | **14.3 s** | 1.43 s |
| 关闭 smux（每次新建 TLS+WS） | 31.0 s | 3.10 s |

> 约 **2.2 倍** 提升，主要来自省掉重复的 TCP/TLS/WS 握手。请求越多、越碎片化，收益越明显。

> 已确认 Gcore 支持自定义回源端口 33333，无需端口映射。

## 4. 执行进度

- [x] 初始化本地 git 仓库
- [x] 生成部署专用 SSH 密钥：`ssh/id_ed25519_gcore`（私钥已 gitignore）
- [x] 探测 VPS：22 端口可连通，SSH banner 为 `OpenSSH_9.6p1 Ubuntu-3ubuntu13.16`
- [x] 安装公钥到 VPS，确认免密登录
- [x] 检查 VPS 现有端口/服务，确定 33333 可用（现有 443/1443/8080/8880/10000/22222/2443 均未改动）
- [x] 安装 Docker Compose v2（VPS 原有 docker 29.1.3，但只有旧版 compose v1）
- [x] 编写 `docker/` 部署包（compose、sing-box 配置、证书脚本、部署脚本）
- [x] 输出 Mihomo 客户端配置（`client/`）
- [x] 在 VPS 上生成自签证书并启动容器（`gcore-singbox`，33333）
- [x] 本地验证：TLS 握手正常、WS 返回 `101 Switching Protocols`、VLESS 客户端经 SOCKS 出网成功（出口 IP = 192.3.212.253）
- [x] 服务端由 Xray 切换为 **sing-box 1.14.8**（`multiplex` 与 Mihomo `smux` 兼容），并用 Mihomo v1.19.32 实测 smux 链路可用
- [x] 通过 Gcore API 创建 CDN 资源：`proxy.lee617.de5.net` → 源站组 `192.3.212.253:33333`（HTTPS 回源、WebSockets、读超时 120s、回源证书校验关闭）
- [x] DNSHE 为 `lee617.de5.net` 添加 `proxy` CNAME → `cl-glc008a18e.gcdn.co`
- [x] 申请边缘 Let's Encrypt 证书（`sslData` 329116，已签发至 2027-03-08）
- [x] 端到端验证：`https://proxy.lee617.de5.net/ws` 返回 `101`；Mihomo+smux 经 CDN 出口 IP = `192.3.212.253`，Google 200，Cloudflare `colo=LAX`

## 5. 交付物

- VPS 上使用 **Docker Compose** 部署代理服务，保持可重复搭建。
- 工作目录 `docker/` 保存与 VPS 上一致的完整部署配置（compose、sing-box 配置、证书生成脚本、说明），便于快速重建。
- `client/` 保存 Clash Verge 合并配置与独立测试配置（均启用 smux），以及 `speedtest_client.py`。
- `docker/speedtest/` 保存无第三方依赖的 Python 流式测速服务；与 sing-box 一起由同一个 Compose 启动，域名分流，不加 Nginx。

## 6. 待确认 / 风险

1. ~~Gcore 是否允许自定义回源端口 33333~~：官方文档已确认支持自定义源站端口（`origin` 可写 `IP:端口`）。
2. **Gcore 回源证书校验**：官方文档确认回源 SSL 校验是**可选开启**的（`proxy_ssl_enabled`，默认关闭）。因此自签证书可直接使用，无需上传 CA。
3. ~~Gcore CDN 是否支持 WebSocket~~：支持，需在资源设置的 **Content → WebSockets** 打开；CNAME 资源默认关闭。
4. **WebSocket 读超时**：默认 30 秒无数据即断开，已把 `proxy_read_timeout` 调到最大 120 秒；smux 空闲被断开后客户端会自动重建底层连接。
5. **代理域名**：采用子域 `proxy.lee617.de5.net`；Gcore 账号的边缘 CNAME 为 `cl-glc008a18e.gcdn.co`（与 `lee617.cc.cd` 共用）。
6. **面板访问**：本机直连 `portal.gcore.com` / `api.gcore.com` 超时；改用用户 Chrome（`browse` 扩展）+ Clash 系统代理 `127.0.0.1:7897` 操作控制台。
7. **免费额度**：Gcore PAYG 每月 1 TB 免费流量；请求数也计入套餐限制，长期大流量需关注用量。
8. **证书签发时序**：资源创建后需先把 DNS CNAME 指到边缘，再 PATCH 资源附带 `sslData` 触发 Let's Encrypt 签发；签发前访问会得到 `503`（`X-CDN-Internal-Status`）。

## 7. 凭据与敏感信息

- 私钥、密码、UUID 等敏感信息不写入本仓库；本地放在 `secrets/`（已 gitignore）。
- VPS 登录方式：优先使用 `ssh/id_ed25519_gcore` 公钥登录。

## 8. 环境备注

- 本机直连 `gcore.com` / Gcore 边缘 IP 的 443 端口超时（地区网络限制）；已通过 VPS SSH SOCKS5 隧道 `127.0.0.1:1080` 兜底。
- `Clash Verge`（`verge-mihomo`）正在运行，系统代理 `127.0.0.1:7897` 可用，`portal.gcore.com`、`api.gcore.com` 均 200。
- OpenCode 已接入 `browse` 扩展，可直接操作用户 Chrome（登录态、扩展、标签页都是真实的）。
- Gcore 账号已用 Google OAuth 登录；Gcore API 走 `Authorization: Bearer <portal-shell:auth:token>`。
- DNS：`de5.net` 的 NS 是 `a/b.ns.dnshe.org`，解析记录在 **DNSHE**（`my.dnshe.com`）管理；`lee617.cc.cd` 在 Gcore DNS。

## 9. VPS 运维速查

```bash
# 状态
ssh -i ssh/id_ed25519_gcore root@192.3.212.253
cd /opt/gcore-proxy && docker compose ps && docker compose logs -f --tail=100

# 重启 / 更新
cd /opt/gcore-proxy && docker compose restart
cd /opt/gcore-proxy && docker compose pull && docker compose up -d --build

# 测速服务自检
curl http://127.0.0.1:33334/healthz
curl -o /dev/null -w '%{http_code} %{size_download}\n' 'http://127.0.0.1:33334/speedtest/binary?size=1'

# 重新生成回源证书
cd /opt/gcore-proxy && ./scripts/gen-cert.sh proxy.lee617.de5.net && docker compose restart

# 校验回源 WS（VPS 本机）
curl -k -i -H 'Connection: Upgrade' -H 'Upgrade: websocket' \
  -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' \
  https://127.0.0.1:33333/ws
```

## 10. Gcore 侧配置（已生效）

| 项目 | 值 |
| --- | --- |
| CDN 资源 ID | `1861394` |
| CDN 资源域名 | `proxy.lee617.de5.net` |
| 源站组 ID | `1540705`（`192.3.212.253:33333`） |
| 回源协议 | `HTTPS` |
| 回源 SSL 校验 | 关闭（`proxy_ssl_enabled: false`） |
| WebSockets | 开启 |
| 读超时 | `120s` |
| 边缘证书 | Let's Encrypt（`sslData` 329116，`notAfter 2027-03-08`，自动续期） |
| DNS | DNSHE：`proxy` CNAME → `cl-glc008a18e.gcdn.co`（TTL 600） |

> 复用既有资源不受影响：`lee617.de5.net` / `lee617.cc.cd` 仍是各自原资源（源站 `192.3.212.253:22222`），本次只新增 `proxy` 子域资源。

## 11. HTTP 测速服务（新增）

为测量“本地无 Clash → Gcore → 洛杉矶 VPS”的实际带宽和延迟，新增独立测速服务。它和代理共用同一台 VPS、同一个 Compose，但使用**独立域名和独立回源端口**，不经过 Nginx，也不触碰现有代理链路。

| 项目 | 值 |
| --- | --- |
| 本地客户端 | `client/speedtest_client.py`（Python 标准库，无第三方依赖） |
| 测速域名 | `speed.lee617.de5.net` |
| Gcore CDN 资源 ID | `1862273` |
| Gcore 源组 ID | `1540843`（`192.3.212.253:33334`） |
| Gcore 回源 | `HTTP://192.3.212.253:33334` |
| CDN 缓存 | 已关闭（`edge_cache_settings.enabled=false`） |
| WebSockets | 关闭（测速不需要） |
| Host 头 | 自定义为 `192.3.212.253:33334` |
| 边缘证书 | Let's Encrypt，`sslData=329134`，签发中 |
| DNSHE | `speed` CNAME → `cl-glc008a18e.gcdn.co`（TTL 600，权威已生效） |
| 服务端 | `docker/speedtest/server.py`，容器 `8080` → 宿主 `33334` |
| 下载接口 | `GET /speedtest/binary?size=100` |
| 延迟接口 | `GET /speedtest/ping` |
| 健康检查 | `GET /healthz` |

客户端用法：

```powershell
python client/speedtest_client.py --url https://speed.lee617.de5.net --size 100
python client/speedtest_client.py --size 100 --json
```

服务端会返回 `Cache-Control: no-store`；Gcore 对这类响应返回 `cache: BYPASS`。用下面的命令确认没有命中边缘缓存：

```bash
curl -sSI 'https://speed.lee617.de5.net/speedtest/binary?size=1' | grep -i '^cache'
```

如果 VPS 启用了防火墙，需要放行 `33334/tcp`。部署由 `deploy.ps1` 完成，其中 `docker compose up -d --build` 会构建 Python 镜像。

## 12. 变更记录

- 2026-12-08：初始化仓库；生成部署 SSH 密钥；探测 VPS 连通性；编写初始方案与进度；确定使用 Docker Compose 部署并在 `docker/` 保留完整配置。
- 2026-12-08：完成 `docker/` 部署包与 `client/` 客户端配置；查阅 Gcore 文档确认自定义回源端口、WebSocket、回源 SSL 校验可选关闭。
- 2026-12-08：安装公钥实现免密登录；安装 docker-compose-v2；部署 `gcore-xray` 到 33333；生成自签证书；验证 WS 101 与 VLESS 出网；建立本地到 VPS 的 SOCKS5 隧道访问 Gcore 面板。
- 2026-12-08：服务端切换为 **sing-box 1.14.8 + multiplex**（兼容 Mihomo `smux`），Mihomo v1.19.32 实测通过。
- 2026-12-08：接入 OpenCode `browse` 扩展操作用户 Chrome；用 Gcore API 创建 CDN 资源与源站组；DNSHE 添加 `proxy` CNAME；签发 Let's Encrypt 边缘证书；端到端验证 `101` 与出网成功。
- 2026-12-08：国内家宽实测（Clash Verge 核心）：smux 开启 10 次小请求 14.3 s，关闭 31.0 s，约 2.2 倍提升。
- 2026-12-08：清理与方案无关的旧物：删除 `docker/xray/`、VPS 上 `/opt/gcore-proxy/xray/`、无用的 `ghcr.io/xtls/xray-core` 镜像及本地测试配置；`docker/` 与 VPS 哈希保持一致。
- 2026-12-08：新增 Python 流式测速服务和客户端；采用域名分流（`speed.lee617.de5.net` → `192.3.212.253:33334`），不引入 Nginx，sing-box 与 `33333` 保持不变；`deploy.ps1` 改用 `docker compose up -d --build`。
- 2026-12-08：通过 IDE 浏览器创建 Gcore CDN 资源 `1862273`（源组 `1540843`），关闭 CDN 缓存、启用 HTTPS 并发起 Let's Encrypt 证书 `329134`；DNSHE 添加 `speed` CNAME 到 `cl-glc008a18e.gcdn.co`。
