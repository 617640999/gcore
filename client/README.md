# Clash Verge / Mihomo 客户端配置

代理入口：`proxy.lee617.de5.net:443`（Gcore CDN 边缘，TLS 由 Gcore 免费证书提供）。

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
    servername: proxy.lee617.de5.net
    client-fingerprint: chrome
    ws-opts:
      path: /ws
      headers:
        Host: proxy.lee617.de5.net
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
| TLS | 开启，SNI = `proxy.lee617.de5.net` |
| 允许不安全证书 | 否（边缘证书由 Gcore 自动签发，受信任） |

> 注意：这里的 TLS 是“客户端 ↔ Gcore 边缘”。Gcore 边缘 ↔ VPS 回源段使用另一张自签证书，客户端无需关心。
