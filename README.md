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
- [ ] 安装公钥到 VPS，确认免密登录
- [ ] 检查 VPS 现有端口/服务，确定 33333 可用
- [ ] 确认 VPS 已安装 Docker + Docker Compose
- [ ] 编写 `docker/docker-compose.yml` 与相关配置，部署 Xray-core（VLESS+WS+TLS，33333）
- [ ] 生成自签证书（SAN=代理域名），放入 `docker/`
- [ ] 配置 Gcore CDN：源站、回源 HTTPS、WebSocket、免费证书
- [ ] 配置 Gcore DNS：代理子域指向 CDN
- [ ] 输出 Clash Verge / Mihomo 客户端配置
- [ ] 端到端验证（CDN 边缘 → 回源 → 出网）

## 5. 交付物

- VPS 上使用 **Docker Compose** 部署代理服务，保持可重复搭建。
- 工作目录 `docker/` 保存与 VPS 上一致的完整部署配置（compose、Xray 配置、证书生成脚本、说明），便于快速重建。

## 6. 待确认 / 风险

1. **Gcore 是否允许自定义回源端口 33333**：需在 CDN 面板确认。
2. **Gcore 回源是否可忽略自签证书错误**：若不能，需给回源域名签发真实证书，或改为回源 HTTP（不满足“回源 SSL”要求）。
3. **Gcore CDN 套餐是否支持 WebSocket**：需在面板确认。
4. 域名具体使用 `lee617.de5.net` 还是子域（如 `proxy.lee617.de5.net`）待定；推荐子域，避免影响根域其他用途。

## 7. 凭据与敏感信息

- 私钥、密码、UUID 等敏感信息不写入本仓库；本地放在 `secrets/`（已 gitignore）。
- VPS 登录方式：优先使用 `ssh/id_ed25519_gcore` 公钥登录。

## 8. 环境备注

- 本机直连 `gcore.com` / Gcore 边缘 IP 的 443 端口超时（地区网络限制）。Gcore 面板的访问计划经 VPS 的 SSH SOCKS 隧道进行。
- `Clash Verge` 当前未开启（本机 127.0.0.1:7897 无监听）。

## 9. 变更记录

- 2026-12-08：初始化仓库；生成部署 SSH 密钥；探测 VPS 连通性；编写初始方案与进度；确定使用 Docker Compose 部署并在 `docker/` 保留完整配置。
