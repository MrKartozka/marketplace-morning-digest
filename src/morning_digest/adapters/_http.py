from __future__ import annotations

import base64
import http.client
import json
import os
from typing import Any
from urllib.parse import unquote, urlsplit

ALLOWED_SCHEMES = frozenset({"https", "http"})


def _resolve_proxy_url(scheme: str, explicit_proxy: str | None) -> str | None:
    if explicit_proxy and explicit_proxy.strip():
        return explicit_proxy.strip()
    env_keys = (
        ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")
        if scheme == "https"
        else ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")
    )
    for key in env_keys:
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return None


def _build_connection(
    url: str,
    timeout_sec: float,
    proxy_url: str | None,
) -> tuple[http.client.HTTPConnection, str, dict[str, str]]:
    parsed = urlsplit(url)
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname:
        raise ValueError(f"Unsupported or invalid HTTP URL scheme: {parsed.scheme!r}")

    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"

    local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    resolved_proxy = (
        None if local and not proxy_url else _resolve_proxy_url(parsed.scheme, proxy_url)
    )
    if not resolved_proxy:
        conn: http.client.HTTPConnection = (
            http.client.HTTPSConnection(parsed.hostname, parsed.port, timeout=timeout_sec)
            if parsed.scheme == "https"
            else http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=timeout_sec)
        )
        return conn, path, {}

    proxy = urlsplit(resolved_proxy)
    if proxy.scheme not in ALLOWED_SCHEMES or not proxy.hostname:
        raise ValueError(f"Unsupported or invalid proxy URL scheme: {proxy.scheme!r}")

    proxy_headers: dict[str, str] = {}
    if proxy.username is not None:
        creds = f"{unquote(proxy.username)}:{unquote(proxy.password or '')}".encode()
        encoded = base64.b64encode(creds).decode("ascii")
        proxy_headers["Proxy-Authorization"] = f"Basic {encoded}"

    proxy_port = proxy.port or (443 if proxy.scheme == "https" else 80)
    if parsed.scheme == "https":
        conn = http.client.HTTPSConnection(proxy.hostname, proxy_port, timeout=timeout_sec)
        conn.set_tunnel(parsed.hostname, parsed.port or 443, headers=proxy_headers or None)
        return conn, path, {}

    conn = http.client.HTTPConnection(proxy.hostname, proxy_port, timeout=timeout_sec)
    return conn, url, proxy_headers


def post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout_sec: float = 15.0,
    proxy_url: str | None = None,
) -> dict[str, Any]:
    conn, request_target, proxy_headers = _build_connection(url, timeout_sec, proxy_url)
    body = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json", **proxy_headers, **(headers or {})}

    try:
        conn.request("POST", request_target, body=body, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8")
        if resp.status >= 400:
            raise OSError(f"HTTP {resp.status}: {raw[:200]}")
        decoded = json.loads(raw)
        if not isinstance(decoded, dict):
            raise ValueError("Expected JSON object in HTTP response.")
        return decoded
    finally:
        conn.close()
