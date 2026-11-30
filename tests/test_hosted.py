"""Hosted mode (hosted.py): the per-IP rate limit, and a tool call over Streamable HTTP with its log line."""

import json

from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from se_jobmarket_mcp import hosted
from se_jobmarket_mcp.server import create_server

MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def test_rate_limit_is_per_ip_and_window(monkeypatch):
    now = [0.0]
    app = hosted.RateLimit(PlainTextResponse("ok"), limit=2, window=60, clock=lambda: now[0])
    client = TestClient(app)

    def get(ip):
        return client.get("/", headers={"X-Forwarded-For": f"6.6.6.6, {ip}"})  # the first entry is forgeable

    assert [get("1.1.1.1").status_code for _ in range(3)] == [200, 200, 429]
    assert get("2.2.2.2").status_code == 200  # another caller has its own count
    assert get("1.1.1.1").headers["Retry-After"] == "61"
    now[0] = 61
    assert get("1.1.1.1").status_code == 200  # the window has passed


def test_tool_call_over_http_is_logged_without_the_caller(fixture_db, capsys):
    call = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "resolve_terms", "arguments": {"terms": ["k8s"], "kind": "skill"}},
    }
    with TestClient(hosted.app(create_server(fixture_db))) as client:
        response = client.post("/mcp", json=call, headers=MCP_HEADERS | {"X-Forwarded-For": "1.2.3.4"})
    assert response.status_code == 200
    assert "kubernetes" in json.dumps(response.json()["result"]["structuredContent"])
    line = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert line | {"ms": 0} == {
        "severity": "INFO",
        "message": "tool call",
        "tool": "resolve_terms",
        "arguments": {"terms": ["k8s"], "kind": "skill"},
        "ms": 0,
        "error": False,
    }
    assert "1.2.3.4" not in json.dumps(line)
