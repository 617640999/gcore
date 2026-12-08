# Clash Verge / Mihomo 客户端配置

代理入口：`proxy.lee617.de5.net:443`（Gcore CDN 边缘，TLS 由 Gcore 免费 Let's Encrypt 证书提供）。

## 方式一：合并到现有订阅（推荐）

在 Clash Verge 的配置 **Merge**（合并）里加入下面的内容，然后保存并重新应用配置：

```yaml
prepend-proxies:
  - name: "GCore-LA"
    type: vless
    server: proxy.lee617.de5.net
    port: 443
    uuid: 36a2c63e-7e62-4d8e-aea5-0ad3c4cd0817
    network: ws
    tls: true
    udp: true
    alpn:
      - http/1.1
    servername: proxy.lee617.de5.net
    client-fingerprint: chrome
    ws-opts:
      path: /ws
      headers:
        Host: proxy.lee617.de5.net
    smux:
      enabled: true
      protocol: smux
      max-connections: 4
      min-streams: 4
      padding: false
      statistic: false
      only-tcp: false
```

然后在代理组中选择 `GCore-LA` 即可。

## 方式二：独立最小配置（用于测试）

见 `client/mihomo-test.yaml`，可临时作为 Clash Verge 的本地配置文件使用，混合端口 `7890`。

## 参数说明

| 参数 | 值 |
| --- | --- |
| 类型 | VLESS |
| 地址 | `proxy.lee617.de5.net` |
| 端口 | `443` |
| UUID | `36a2c63e-7e62-4d8e-aea5-0ad3c4cd0817` |
| 传输 | WebSocket |
| WS 路径 | `/ws` |
| ALPN | `http/1.1`（CDN 边缘 WS 需要） |
| TLS | 开启，SNI = `proxy.lee617.de5.net`，校验边缘 LE 证书 |
| 多路复用 | `smux`（sing-mux），`max-connections: 4`、`min-streams: 4` |

> 注意：这里的 TLS 是“客户端 ↔ Gcore 边缘”。Gcore 边缘 ↔ VPS 回源段使用另一张自签证书（已关闭回源校验），客户端无需关心。

## 为什么要 smux

- 每次请求都新建 TCP/TLS/WS 连接，会付出一整轮握手 RTT（CDN 还会额外回源）。
- `smux` 把多条逻辑流复用进少量底层连接，后续请求直接在同一连接里开流。
- `max-connections: 4`：最多 4 条底层连接；`min-streams: 4`：每条连接攒够 4 条流再考虑新开，避免连接数暴涨。
- `only-tcp: false`：UDP（QUIC/DNS）也走复用；若某些 UDP 应用异常，可改为 `true`。

### 兼容性

- Mihomo `smux` 只支持 **sing-mux**（sing-box / mihomo 服务端），**不支持** Xray 的 Mux.Cool。
- 因此服务端已从 Xray 切换为 `sing-box 1.14.8`。
- Mihomo v1.19.32 已实测：`smux` + VLESS/WS/TLS 经 Gcore CDN 出网正常。

### 实测对比（国内家宽 → Gcore → 洛杉矶）

10 个连续的 `https://api.ipify.org` 小请求，仅切换 `smux.enabled`：

| 配置 | 总耗时 | 平均 |
| --- | --- | --- |
| 开启 smux | 14.3 s | 1.43 s |
| 关闭 smux | 31.0 s | 3.10 s |

提升约 2.2 倍，主要来自省掉重复的 TCP/TLS/WS 握手。
