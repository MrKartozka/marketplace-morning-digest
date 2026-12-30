from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from morning_digest.adapters._http import _build_connection, _resolve_proxy_url, post_json
from morning_digest.adapters.llm_client import (
    OpenAICompatibleSummaryGenerator,
)
from morning_digest.adapters.telegram import TelegramNotifier
from morning_digest.domain.models import AnalysisReport

PROMPT_FILE = Path(__file__).resolve().parents[2] / "prompts" / "morning_digest_prompt.md"


def _dummy_report() -> AnalysisReport:
    return AnalysisReport(
        period_start="2026-12-25",
        period_end="2026-12-27",
        total_skus=1,
        healthy_skus=1,
        total_revenue_rub=10000.0,
        total_ad_spend_rub=1000.0,
        store_drr_pct=10.0,
    )


def _start_stub_server(response_body: dict[str, Any], status: int = 200) -> tuple[HTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            raw = json.dumps(response_body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}"


def test_post_json_rejects_non_http_schemes() -> None:
    with pytest.raises(ValueError, match="Unsupported or invalid HTTP URL scheme"):
        post_json("file:///etc/passwd", {"ok": True})


def test_post_json_roundtrip_and_http_error() -> None:
    server, base_url = _start_stub_server({"ok": True, "value": 7})
    try:
        assert post_json(f"{base_url}/ping?v=1", {"a": 1}) == {"ok": True, "value": 7}
    finally:
        server.shutdown()
        server.server_close()

    err_server, err_url = _start_stub_server({"error": "bad"}, status=500)
    try:
        with pytest.raises(OSError, match="HTTP 500"):
            post_json(f"{err_url}/fail", {"a": 1})
    finally:
        err_server.shutdown()
        err_server.server_close()


def test_llm_client_loads_prompt_and_parses_chat_completion() -> None:
    loaded = PROMPT_FILE.read_text(encoding="utf-8")
    assert "## System Prompt" in loaded
    assert "## User Prompt" in loaded
    assert "{signals}" in loaded

    server, base_url = _start_stub_server({"choices": [{"message": {"content": "{}"}}]})
    try:
        client = OpenAICompatibleSummaryGenerator(
            api_key="test-key",
            base_url=base_url,
            model="gpt-4o-mini",
            prompt_path=PROMPT_FILE,
        )
        assert client.generate(_dummy_report()) == "{}"
    finally:
        server.shutdown()
        server.server_close()


def test_model_requires_encrypted_remote_connection() -> None:
    client = OpenAICompatibleSummaryGenerator(
        "test-key", "http://example.org/v1", "test", PROMPT_FILE
    )
    with pytest.raises(ValueError, match="HTTPS"):
        client.generate(_dummy_report())


def test_telegram_notifier_handles_missing_creds_and_responses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ok, status = TelegramNotifier("", "").send("hello")
    assert ok is False
    assert status == "missing_telegram_credentials"

    monkeypatch.setattr(
        "morning_digest.adapters.telegram.post_json",
        lambda **_kwargs: {"ok": True, "result": {"message_id": 99}},
    )
    ok_sent, sent_status = TelegramNotifier("tok", "123").send("hello")
    assert ok_sent is True
    assert sent_status == "sent:message_id=99"

    monkeypatch.setattr(
        "morning_digest.adapters.telegram.post_json",
        lambda **_kwargs: {"ok": False, "description": "Bad Request"},
    )
    ok_err, err_status = TelegramNotifier("tok", "123").send("hello")
    assert ok_err is False
    assert err_status == "telegram_error:Bad Request"

    def _raise_timeout(**_kwargs: object) -> dict[str, Any]:
        raise TimeoutError("timed out")

    monkeypatch.setattr("morning_digest.adapters.telegram.post_json", _raise_timeout)
    ok_net, net_status = TelegramNotifier("tok", "123").send("hello")
    assert ok_net is False
    assert net_status == "network_error:TimeoutError"


def test_post_json_rejects_non_object_json_response() -> None:
    class ListHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            raw = b"[1, 2, 3]"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), ListHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        with pytest.raises(ValueError, match="Expected JSON object"):
            post_json(f"http://{host}:{port}/list", {"a": 1})
    finally:
        server.shutdown()
        server.server_close()


def test_resolve_proxy_and_build_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    monkeypatch.delenv("ALL_PROXY", raising=False)
    monkeypatch.delenv("all_proxy", raising=False)
    assert _resolve_proxy_url("https", None) is None
    assert _resolve_proxy_url("https", " http://p:8080 ") == "http://p:8080"

    monkeypatch.setenv("HTTPS_PROXY", "http://env-proxy:3128")
    assert _resolve_proxy_url("https", None) == "http://env-proxy:3128"

    with pytest.raises(ValueError, match="Unsupported or invalid proxy URL scheme"):
        _build_connection("https://api.telegram.org/bot/x", 5.0, "socks5://127.0.0.1:1080")

    conn, target, _headers = _build_connection(
        "https://api.telegram.org/bot/sendMessage",
        5.0,
        "http://user:pass@127.0.0.1:8080",
    )
    assert target == "/bot/sendMessage"
    conn.close()


def test_post_json_forwards_via_http_proxy_with_auth() -> None:
    captured: dict[str, str] = {}

    class ProxyHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            captured["path"] = self.path
            captured["auth"] = self.headers.get("Proxy-Authorization", "")
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            raw = b'{"ok": true, "via": "proxy"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), ProxyHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        result = post_json(
            "http://example.invalid/hook",
            {"ping": 1},
            proxy_url=f"http://alice:secret@{host}:{port}",
        )
        assert result == {"ok": True, "via": "proxy"}
        assert captured["path"] == "http://example.invalid/hook"
        assert captured["auth"].startswith("Basic ")
    finally:
        server.shutdown()
        server.server_close()
