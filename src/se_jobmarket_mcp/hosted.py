"""Hosted mode: Streamable HTTP for Cloud Run, open to all, with a per-IP rate limit and JSON logs (CLAUDE.md §5.4).

Stateless JSON responses, so any instance can answer any request and an idle service scales to zero. Client IPs are
held in memory for the rate-limit window only: they are never logged (uvicorn's access log is off).
"""

import json
import sys
import time
from collections import deque
from typing import Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.responses import JSONResponse

LIMIT = 60  # requests per IP per minute; one question takes an assistant ~5-10 requests
WINDOW = 60.0


def client_ip(scope: dict) -> str:
    """The caller's IP. Cloud Run appends it to X-Forwarded-For, so the last entry is the one a client can't forge."""
    for name, value in scope.get("headers", []):
        if name == b"x-forwarded-for":
            return value.decode().rsplit(",", 1)[-1].strip()
    return (scope.get("client") or ("unknown",))[0]


class RateLimit:
    """ASGI middleware: at most `limit` requests per IP in any `window` seconds, else 429 with Retry-After.

    shortcut: the count is per instance (Cloud Run runs at most 2), so a caller can get up to 2x the limit; move it to
    a shared store if abuse shows up in the logs."""

    def __init__(self, app, limit: int = LIMIT, window: float = WINDOW, clock=time.monotonic):
        self.app, self.limit, self.window, self.clock = app, limit, window, clock
        self.hits: dict[str, deque[float]] = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":  # lifespan: starts the MCP session manager
            return await self.app(scope, receive, send)
        now, ip = self.clock(), client_ip(scope)
        if len(self.hits) > 10_000:  # forget callers whose window has passed
            self.hits = {k: q for k, q in self.hits.items() if q and q[-1] > now - self.window}
        q = self.hits.setdefault(ip, deque())
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            retry = int(q[0] + self.window - now) + 1
            message = f"Rate limit: {self.limit} requests per minute per IP. Retry in {retry} s."
            return await JSONResponse({"error": message}, 429, {"Retry-After": str(retry)})(scope, receive, send)
        q.append(now)
        await self.app(scope, receive, send)


def log(**fields: Any) -> None:
    """One JSON line on stderr, which Cloud Run turns into a structured log entry."""
    print(json.dumps({"severity": "INFO", **fields}, ensure_ascii=False, default=str), file=sys.stderr, flush=True)


async def log_tool_calls(ctx, call_next):
    """MCP middleware: log each tool call: name, arguments, duration, failure. Nothing about the caller."""
    if ctx.method != "tools/call":
        return await call_next(ctx)
    start, failed = time.perf_counter(), True
    try:
        result = await call_next(ctx)
        failed = bool(result.get("isError") if isinstance(result, dict) else getattr(result, "is_error", False))
        return result
    finally:
        params = ctx.params or {}
        ms = round(1000 * (time.perf_counter() - start))
        log(message="tool call", tool=params.get("name"), arguments=params.get("arguments"), ms=ms, error=failed)


def app(server: MCPServer, limit: int = LIMIT):
    server.middleware.append(log_tool_calls)
    return RateLimit(server.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0"), limit)


def run(server: MCPServer, port: int) -> None:
    log(message="serving", port=port)
    uvicorn.run(app(server), host="0.0.0.0", port=port, access_log=False, log_level="warning")
