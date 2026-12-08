# Gcore CDN 中转洛杉矶 VPS 代理（Mihomo/Clash Verge）

## 1. 目标

国内家宽（Clash Verge + Mihomo v1.19.32）访问互联网时，经 **Gcore CDN** 中转，回源到洛杉矶 VPS 的代理服务，改善晚高峰国际链路质量。

```
[Clash Verge / Mihomo]
    │  VLESS over WebSocket over TLS :443
    │  SNI/Host = 代理域名（Gcore 边缘证书）
    ▼
[Gcore CDN 边缘节点]  ← 免费 SSL 证书（Let's Encrypt）
    │  HTTPS 回源到 192.3.212.253:33333
    │  Host/SNI = 代理域名，接受自签/忽略证书校验
    ▼
[VPS 192.3.212.253:33333]
    │  Xray-core：VLESS + WS + TLS（自签证书）
    ▼
[互联网]
```

## 2. 关键约束

- VPS：`192.3.212.253`（洛杉矶）。
- 域名：`lee617.de5.net`（DNSHE 注册），NS 托管在 **Gcore DNS** 解析。
- 代理服务端口：**33333**（禁止改动 VPS 上已有端口）。
- Gcore 回源端口：**33333**。
- Gcore 边缘使用免费 SSL；Gcore → VPS 回源段需要单独配置 SSL。
- 客户端：Clash Verge + Mihomo `v1.19.32`。
- 工作方式：每次工作更新本 README；每次变更用 git 提交，便于回滚。

## 3. 方案选型

| 环节 | 选型 | 原因 |
| --- | --- | --- |
| 隧道协议 | VLESS + WebSocket + TLS | 可穿透 CDN（CDN 只转发 HTTP/WS），Mihomo 原生支持 |
| 服务端 | Xray-core（Docker Compose 部署） | 稳定、配置简单，支持 WS/TLS 回源；便于一键重建 |
| CDN | Gcore CDN | 已在用，支持 WebSocket 与免费证书 |
| 回源 SSL | 自签证书 + 关闭回源证书校验（若面板支持） | 无需为回源单独签发证书；边缘证书仍是可信免费证书 |
| DNS | Gcore DNS | 域名已托管在 Gcore |

> 备选：若 Gcore 不支持自定义回源端口 33333，需要在面板确认；仍以 33333 为服务端监听端口，再考虑端口映射方案。

## 4. 执行进度

- [x] 初始化本地 git 仓库
- [x] 生成部署专用 SSH 密钥：`ssh/id_ed25519_gcore`（私钥已 gitignore）
- [x] 探测 VPS：22 端口可连通，SSH banner 为 `OpenSSH_9.6p1 Ubuntu-3ubuntu13.16`
- [x] 安装公钥到 VPS，确认免密登录
- [x] 检查 VPS 现有端口/服务，确定 33333 可用（现有 443/1443/8080/8880/10000/22222/2443 均未改动）
- [x] 安装 Docker Compose v2（VPS 原有 docker 29.1.3，但只有旧版 compose v1）
- [x] 编写 `docker/` 部署包（compose、Xray 配置、证书脚本、部署脚本）
- [x] 输出 Mihomo 客户端配置（`client/`）
- [x] 在 VPS 上生成自签证书并启动容器（`gcore-xray`，33333）
- [x] 本地验证：TLS 握手正常、WS 返回 `101 Switching Protocols`、VLESS 客户端经 SOCKS 出网成功（出口 IP = 192.3.212.253）
- [ ] 配置 Gcore CDN：源站、回源 HTTPS、WebSocket、免费证书
- [ ] 配置 Gcore DNS：代理子域指向 CDN
- [ ] 端到端验证（CDN 边缘 → 回源 → 出网）

## 5. 交付物

- VPS 上使用 **Docker Compose** 部署代理服务，保持可重复搭建。
- 工作目录 `docker/` 保存与 VPS 上一致的完整部署配置（compose、Xray 配置、证书生成脚本、说明），便于快速重建。

## 6. 待确认 / 风险

1. ~~Gcore 是否允许自定义回源端口 33333~~：官方文档已确认支持自定义源站端口（`origin` 可写 `IP:端口`）。
2. **Gcore 回源证书校验**：官方文档确认回源 SSL 校验是**可选开启**的（`proxy_ssl_enabled`，默认关闭）。因此自签证书可直接使用，无需上传 CA。
3. ~~Gcore CDN 是否支持 WebSocket~~：支持，需在资源设置的 **Content → WebSockets** 打开；CNAME 资源默认关闭。
4. **WebSocket 读超时**：默认 30 秒无数据即断开，需把 `proxy_read_timeout` 调到最大 120 秒（非企业版上限），客户端空闲重连可接受。
5. **代理域名**：采用子域 `proxy.lee617.de5.net`（根域做 CNAME 可能受 apex 限制），CDN 返回的 CNAME 目标形如 `cl-*.gcdn.co`。
6. **面板访问**：本机直连 `portal.gcore.com` / `api.gcore.com` 超时，需经 VPS SSH SOCKS 隧道登录。

## 7. 凭据与敏感信息

- 私钥、密码、UUID 等敏感信息不写入本仓库；本地放在 `secrets/`（已 gitignore）。
- VPS 登录方式：优先使用 `ssh/id_ed25519_gcore` 公钥登录。

## 8. 环境备注

- 本机直连 `gcore.com` / Gcore 边缘 IP 的 443 端口超时（地区网络限制）。已通过 VPS 建立 SSH SOCKS5 隧道 `127.0.0.1:1080`，可访问 `portal.gcore.com`（HTTP 200）。
- `Clash Verge` 当前未开启（本机 127.0.0.1:7897 无监听）。
- OpenCode 内置浏览器当前处于 `browser.disconnected`（服务重启后未重新连上）。临时用 Edge + SOCKS 隧道登录 Gcore 面板。
- Gcore 账号使用 Google OAuth 登录，需要本人完成。

## 9. VPS 运维速查

```bash
# 状态
ssh -i ssh/id_ed25519_gcore root@192.3.212.253
cd /opt/gcore-proxy && docker compose ps && docker compose logs -f --tail=100

# 重启 / 更新
cd /opt/gcore-proxy && docker compose restart
cd /opt/gcore-proxy && docker compose pull && docker compose up -d

# 重新生成回源证书
cd /opt/gcore-proxy && ./scripts/gen-cert.sh proxy.lee617.de5.net && docker compose restart
```

## 10. Gcore 侧待配置项（API/面板）

| 项目 | 值 |
| --- | --- |
| CDN 资源域名 | `proxy.lee617.de5.net` |
| 源站 | `192.3.212.253:33333` |
| 回源协议 | `HTTPS` |
| 回源 SSL 校验 | 关闭（自签证书） |
| WebSockets | 开启 |
| 读超时 | `120s`（最大） |
| 边缘证书 | Gcore 免费 Let's Encrypt |
| DNS | CNAME `proxy` → Gcore 账号 CNAME（`cl-*.gcdn.co`） |

## 11. 变更记录

- 2026-12-08：初始化仓库；生成部署 SSH 密钥；探测 VPS 连通性；编写初始方案与进度；确定使用 Docker Compose 部署并在 `docker/` 保留完整配置。
- 2026-12-08：完成 `docker/` 部署包与 `client/` 客户端配置；查阅 Gcore 文档确认自定义回源端口、WebSocket、回源 SSL 校验可选关闭。
- 2026-12-08：安装公钥实现免密登录；安装 docker-compose-v2；部署 `gcore-xray` 到 33333；生成自签证书；验证 WS 101 与 VLESS 出网；建立本地到 VPS 的 SOCKS5 隧道访问 Gcore 面板。
