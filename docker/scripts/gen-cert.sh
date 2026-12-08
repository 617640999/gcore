#!/usr/bin/env bash
# 生成回源用的自签 TLS 证书（Gcore 默认不校验回源证书，因此自签即可）
# 用法: ./scripts/gen-cert.sh [域名]
set -euo pipefail

DOMAIN="${1:-proxy.lee617.de5.net}"
BASE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
CERT_DIR="$BASE_DIR/certs"
mkdir -p "$CERT_DIR"

openssl req -x509 -nodes -newkey rsa:2048 -sha256 -days 3650 \
  -keyout "$CERT_DIR/privkey.pem" \
  -out "$CERT_DIR/fullchain.pem" \
  -subj "/C=CN/O=GCore Proxy/CN=$DOMAIN" \
  -addext "subjectAltName=DNS:$DOMAIN,DNS:lee617.de5.net,IP:192.3.212.253" \
  -addext "keyUsage=digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth"

# sing-box 容器以非 root 用户运行，私钥需可读
chmod 644 "$CERT_DIR/privkey.pem"
chmod 644 "$CERT_DIR/fullchain.pem"

echo "证书已生成:"
echo "  $CERT_DIR/fullchain.pem"
echo "  $CERT_DIR/privkey.pem"
openssl x509 -in "$CERT_DIR/fullchain.pem" -noout -subject -issuer -dates
