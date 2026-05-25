"""MCP client failure-shape tests with no Eagle calls."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest


def _load_eagle_client():
    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))
    import eagle_client

    return eagle_client


class _FakeResponse:
    def __init__(self, body: str):
        self._body = body.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return self._body


def _sse(result: dict) -> str:
    return "event: message\n" + "data: " + json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "result": result,
    })


def test_item_add_tags_non_json_mcp_content_raises_eagle_api_error(monkeypatch):
    eagle_client = _load_eagle_client()

    def fake_urlopen(req, timeout):
        return _FakeResponse(_sse({
            "content": [{"type": "text", "text": "Added tags to 1 item"}],
        }))

    monkeypatch.setattr(eagle_client.urllib.request, "urlopen", fake_urlopen)

    client = eagle_client.EagleClient(timeout=1)
    with pytest.raises(eagle_client.EagleAPIError, match="text is not JSON"):
        client.item_add_tags("ITEM1", ["status:needs-review"])


def test_item_add_tags_json_string_mcp_content_raises_eagle_api_error(monkeypatch):
    eagle_client = _load_eagle_client()

    def fake_urlopen(req, timeout):
        return _FakeResponse(_sse({
            "content": [{"type": "text", "text": json.dumps("Added tags to 1 item")}],
        }))

    monkeypatch.setattr(eagle_client.urllib.request, "urlopen", fake_urlopen)

    client = eagle_client.EagleClient(timeout=1)
    with pytest.raises(eagle_client.EagleAPIError, match="expected JSON object"):
        client.item_add_tags("ITEM1", ["status:needs-review"])


def test_item_add_tags_unexpected_mcp_response_shape_raises_eagle_api_error(monkeypatch):
    eagle_client = _load_eagle_client()

    def fake_urlopen(req, timeout):
        return _FakeResponse(_sse({"message": "ok"}))

    monkeypatch.setattr(eagle_client.urllib.request, "urlopen", fake_urlopen)

    client = eagle_client.EagleClient(timeout=1)
    with pytest.raises(eagle_client.EagleAPIError, match="missing content"):
        client.item_add_tags("ITEM1", ["status:needs-review"])


def test_malformed_mcp_response_excerpt_redacts_token(monkeypatch):
    eagle_client = _load_eagle_client()

    def fake_urlopen(req, timeout):
        return _FakeResponse('{"token":"secret-value","message":"not a JSON-RPC result"}')

    monkeypatch.setattr(eagle_client.urllib.request, "urlopen", fake_urlopen)

    client = eagle_client.EagleClient(timeout=1)
    with pytest.raises(eagle_client.EagleAPIError) as exc:
        client.item_add_tags("ITEM1", ["status:needs-review"])

    assert "secret-value" not in str(exc.value)
    assert "[redacted]" in str(exc.value)


def test_item_add_tags_mcp_error_is_eagle_api_error(monkeypatch):
    eagle_client = _load_eagle_client()

    def fake_urlopen(req, timeout):
        return _FakeResponse(
            "event: message\n"
            'data: {"jsonrpc":"2.0","id":1,"error":{"code":-32000,"message":"item not found"}}'
        )

    monkeypatch.setattr(eagle_client.urllib.request, "urlopen", fake_urlopen)

    client = eagle_client.EagleClient(timeout=1)
    with pytest.raises(eagle_client.EagleAPIError, match="item not found"):
        client.item_add_tags("ITEM1", ["status:needs-review"])
