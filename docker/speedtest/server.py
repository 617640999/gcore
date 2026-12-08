#!/usr/bin/env python3
"""Streaming random-binary HTTP speed test service."""

from __future__ import annotations

import json
import math
import os
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HOST = os.environ.get("SPEEDTEST_HOST", "0.0.0.0")
PORT = int(os.environ.get("SPEEDTEST_PORT", "8080"))
MAX_MB = float(os.environ.get("SPEEDTEST_MAX_MB", "1024"))
TOKEN = os.environ.get("SPEEDTEST_TOKEN", "").strip()
CHUNK_BYTES = 1024 * 1024
MIB = 1024 * 1024

DESCRIPTION = {
    "service": "gcore-speedtest",
    "endpoints": {
        "GET /healthz": "health check",
        "GET /speedtest/ping": "tiny uncached response for latency",
        "GET /speedtest/binary?size=100": "stream size MiB of random bytes",
    },
    "note": "1 MB in this service means 1 MiB = 1048576 bytes.",
    "max_mb": MAX_MB,
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "GCoreSpeedTest/1.0"

    def _authorized(self, query: dict[str, list[str]]) -> bool:
        if not TOKEN:
            return True
        supplied = self.headers.get("X-Speedtest-Token") or query.get("token", [""])[0]
        return supplied == TOKEN

    def _no_store(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        no_store: bool = True,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if no_store:
            self._no_store()
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(
        self,
        payload: dict,
        status: int = 200,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8", extra_headers=extra_headers)

    def _parse_size(self, query: dict[str, list[str]]) -> int:
        raw = query.get("size", ["10"])[0]
        try:
            size_mb = float(raw)
        except (TypeError, ValueError):
            raise ValueError("size must be a number in MiB")

        if not math.isfinite(size_mb) or size_mb <= 0:
            raise ValueError("size must be greater than 0")
        if size_mb > MAX_MB:
            raise ValueError(f"size must be <= {MAX_MB:g} MiB")

        return int(round(size_mb * MIB))

    def _send_binary(self, size_bytes: int, query: dict[str, list[str]]) -> None:
        request_id = uuid.uuid4().hex
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size_bytes))
        self.send_header("X-Content-Type-Options", "nosniff")
        self._no_store()
        self.send_header("X-Speedtest-Expected-Bytes", str(size_bytes))
        self.send_header("X-Speedtest-Size-MiB", f"{size_bytes / MIB:.2f}")
        self.send_header("X-Speedtest-Request-Id", request_id)
        self.end_headers()

        if self.command == "HEAD":
            return

        remaining = size_bytes
        try:
            while remaining > 0:
                chunk = min(CHUNK_BYTES, remaining)
                self.wfile.write(os.urandom(chunk))
                remaining -= chunk
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _route(self) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query, keep_blank_values=True)

        if path == "/healthz":
            self._send_json({"status": "ok", "time": time.time(), "max_mb": MAX_MB})
            return

        if path == "/":
            self._send_json(DESCRIPTION)
            return

        if path == "/speedtest":
            self._send_json(
                {
                    **DESCRIPTION,
                    "example": "GET /speedtest/binary?size=100",
                }
            )
            return

        if not self._authorized(query):
            self._send_json({"error": "unauthorized"}, status=401)
            return

        if path == "/speedtest/ping":
            self._send_json(
                {
                    "ok": True,
                    "time": time.time(),
                    "request_id": uuid.uuid4().hex,
                }
            )
            return

        if path in ("/speedtest/binary", "/speedtest/download"):
            try:
                size_bytes = self._parse_size(query)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
                return
            self._send_binary(size_bytes, query)
            return

        self._send_json({"error": "not found"}, status=404)

    def do_GET(self) -> None:
        self._route()

    def do_HEAD(self) -> None:
        self._route()


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    print(
        f"speedtest listening on http://{HOST}:{PORT} "
        f"(max_mb={MAX_MB:g}, token={'on' if TOKEN else 'off'})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
