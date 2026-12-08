#!/usr/bin/env python3
"""Measure HTTP latency and download throughput of the GCore speed-test endpoint."""

from __future__ import annotations

import argparse
import http.client
import json
import ssl
import statistics
import sys
import time
import uuid
from urllib.parse import urlencode, urlsplit

MIB = 1024 * 1024
READ_CHUNK = 256 * 1024


def parse_target(raw: str) -> tuple[str, str, int, str]:
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL scheme must be http or https")
    if not parsed.hostname:
        raise ValueError("URL must contain a host")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    base = parsed.path.rstrip("/")
    for suffix in (
        "/speedtest/binary",
        "/speedtest/download",
        "/speedtest/ping",
        "/speedtest",
    ):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return parsed.scheme, parsed.hostname, port, base


def build_headers(args: argparse.Namespace) -> dict[str, str]:
    headers = {
        "User-Agent": "gcore-speedtest-client/1.0",
        "Accept-Encoding": "identity",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    if args.token:
        headers["X-Speedtest-Token"] = args.token
    return headers


def open_connection(args: argparse.Namespace):
    if args.scheme == "https":
        context = ssl.create_default_context()
        if args.insecure:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(
            args.host, args.port, timeout=args.timeout, context=context
        )
    else:
        conn = http.client.HTTPConnection(args.host, args.port, timeout=args.timeout)

    started = time.perf_counter()
    conn.connect()
    connect_ms = (time.perf_counter() - started) * 1000
    return conn, connect_ms


def request_path(base: str, endpoint: str, query: dict[str, str]) -> str:
    return f"{base}/speedtest/{endpoint}?{urlencode(query)}"


def run_pings(args: argparse.Namespace, headers: dict[str, str]) -> dict:
    connect_samples: list[float] = []
    ttfb_samples: list[float] = []
    total_samples: list[float] = []

    for _ in range(args.pings):
        conn, connect_ms = open_connection(args)
        connect_samples.append(connect_ms)
        path = request_path(
            args.base_path, "ping", {"nocache": uuid.uuid4().hex}
        )
        try:
            started = time.perf_counter()
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            ttfb_ms = (time.perf_counter() - started) * 1000
            body = response.read()
            total_ms = (time.perf_counter() - started) * 1000
            if response.status != 200:
                raise RuntimeError(f"ping HTTP {response.status}: {body[:200]!r}")
            ttfb_samples.append(ttfb_ms)
            total_samples.append(total_ms)
        finally:
            conn.close()

    return {
        "connect_ms": {
            "samples": connect_samples,
            "min": min(connect_samples),
            "avg": statistics.mean(connect_samples),
            "max": max(connect_samples),
        },
        "ttfb_ms": {
            "samples": ttfb_samples,
            "min": min(ttfb_samples),
            "avg": statistics.mean(ttfb_samples),
            "max": max(ttfb_samples),
        },
        "total_ms": {
            "samples": total_samples,
            "min": min(total_samples),
            "avg": statistics.mean(total_samples),
            "max": max(total_samples),
        },
    }


def run_download(args: argparse.Namespace, headers: dict[str, str]) -> dict:
    conn, connect_ms = open_connection(args)
    path = request_path(
        args.base_path,
        "binary",
        {"size": str(args.size), "nocache": uuid.uuid4().hex},
    )
    warnings: list[str] = []

    try:
        started = time.perf_counter()
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        ttfb = time.perf_counter() - started

        if response.status != 200:
            body = response.read()
            raise RuntimeError(
                f"download HTTP {response.status}: {body[:200]!r}"
            )

        expected = int(
            response.getheader("X-Speedtest-Expected-Bytes")
            or response.getheader("Content-Length")
            or 0
        )
        transfer_started = time.perf_counter()
        received = 0
        while True:
            chunk = response.read(READ_CHUNK)
            if not chunk:
                break
            received += len(chunk)
        transfer_finished = time.perf_counter()
        total = transfer_finished - started
        transfer = transfer_finished - transfer_started

        if expected and received != expected:
            warnings.append(
                f"received {received} bytes, expected {expected} bytes; "
                "check CDN cache rules"
            )
    finally:
        conn.close()

    if transfer <= 0 or total <= 0:
        raise RuntimeError("invalid timing result")

    return {
        "requested_mib": args.size,
        "received_bytes": received,
        "connect_ms": connect_ms,
        "ttfb_ms": ttfb * 1000,
        "transfer_seconds": transfer,
        "total_seconds": total,
        "transfer_mib_per_s": received / MIB / transfer,
        "transfer_mbps": received * 8 / 1_000_000 / transfer,
        "overall_mib_per_s": received / MIB / total,
        "overall_mbps": received * 8 / 1_000_000 / total,
        "warnings": warnings,
    }


def print_human_report(result: dict) -> None:
    latency = result["latency"]
    download = result["download"]
    target = result["target"]

    base = target["base_path"]
    endpoint_path = f"{base}/speedtest" if base else "/speedtest"
    print(f"目标: {target['scheme']}://{target['host']}:{target['port']}")
    print(f"路径: {endpoint_path}")
    print("说明: 本脚本不使用系统/环境代理；HTTPS 连接耗时包含 TLS 握手")
    print()
    print("延迟:")
    print(
        f"  连接建立(DNS+TCP+TLS): "
        f"min {latency['connect_ms']['min']:.1f} / "
        f"avg {latency['connect_ms']['avg']:.1f} / "
        f"max {latency['connect_ms']['max']:.1f} ms"
    )
    print(
        f"  首包 TTFB: "
        f"min {latency['ttfb_ms']['min']:.1f} / "
        f"avg {latency['ttfb_ms']['avg']:.1f} / "
        f"max {latency['ttfb_ms']['max']:.1f} ms"
    )
    print(
        f"  完整请求: "
        f"min {latency['total_ms']['min']:.1f} / "
        f"avg {latency['total_ms']['avg']:.1f} / "
        f"max {latency['total_ms']['max']:.1f} ms"
    )
    print()
    print("下载:")
    print(
        f"  大小: {download['received_bytes']} bytes "
        f"({download['received_bytes'] / MIB:.2f} MiB)"
    )
    print(f"  连接建立: {download['connect_ms']:.1f} ms")
    print(f"  首包 TTFB: {download['ttfb_ms']:.1f} ms")
    print(f"  纯传输耗时: {download['transfer_seconds']:.3f} s")
    print(f"  全程耗时: {download['total_seconds']:.3f} s")
    print(
        f"  下载速度(纯传输): {download['transfer_mib_per_s']:.2f} MiB/s "
        f"({download['transfer_mbps']:.2f} Mbps)"
    )
    print(
        f"  下载速度(含握手): {download['overall_mib_per_s']:.2f} MiB/s "
        f"({download['overall_mbps']:.2f} Mbps)"
    )
    for warning in result["warnings"]:
        print(f"  警告: {warning}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Test latency and HTTP download throughput through GCore CDN."
    )
    parser.add_argument(
        "--url",
        default="https://speed.lee617.de5.net",
        help=(
            "base URL of the speed service "
            "(default: https://speed.lee617.de5.net)"
        ),
    )
    parser.add_argument(
        "--size", type=float, default=100.0, help="download size in MiB (default: 100)"
    )
    parser.add_argument(
        "--pings", type=int, default=5, help="number of latency samples (default: 5)"
    )
    parser.add_argument(
        "--timeout", type=float, default=30.0, help="socket timeout seconds (default: 30)"
    )
    parser.add_argument("--token", help="optional X-Speedtest-Token value")
    parser.add_argument(
        "--insecure", action="store_true", help="skip TLS verification (local testing only)"
    )
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.size <= 0:
            raise ValueError("size must be greater than 0")
        if args.pings < 1:
            raise ValueError("pings must be at least 1")
        if args.timeout <= 0:
            raise ValueError("timeout must be greater than 0")

        args.scheme, args.host, args.port, args.base_path = parse_target(args.url)
        headers = build_headers(args)
        result = {
            "target": {
                "scheme": args.scheme,
                "host": args.host,
                "port": args.port,
                "base_path": args.base_path,
            },
            "latency": run_pings(args, headers),
            "download": run_download(args, headers),
            "warnings": [],
        }
        result["warnings"] = result["download"].pop("warnings")

        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print_human_report(result)
        return 0
    except Exception as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"测速失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
