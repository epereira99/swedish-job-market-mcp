"""Thin OpenRouter wrapper. Used by the pipeline and evals only; the MCP server never calls an LLM."""

import json
import os
from pathlib import Path

import httpx

from se_jobmarket_mcp.pipeline.download import _retry

URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT = httpx.Timeout(180, connect=30)


def api_key() -> str:
    if key := os.environ.get("OPENROUTER_API_KEY"):
        return key
    env = Path(".env")
    for line in env.read_text().splitlines() if env.exists() else []:  # KEY=value lines; no python-dotenv needed
        if line.startswith("OPENROUTER_API_KEY=") and line.split("=", 1)[1].strip():
            return line.split("=", 1)[1].strip()
    raise RuntimeError("OPENROUTER_API_KEY is not set: copy .env.example to .env and fill it in")


def _parse(content: str) -> dict:
    content = content.strip()
    if content.startswith("```"):  # some providers wrap JSON in a code fence despite the schema
        content = content.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(content)


def complete_json(model: str, system: str, user: str, schema: dict, reasoning: bool = False) -> tuple[dict, dict]:
    """One chat call constrained to a JSON schema. Returns (parsed JSON, usage with `cost` in USD).

    Reasoning is off by default: on a 1-page labelling task it cost DeepSeek ~9k hidden tokens per ad (10x the price)
    for no visible gain. No temperature: reasoning models reject it, and results are cached rather than re-sampled."""
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "reasoning": {"enabled": reasoning},
        "response_format": {"type": "json_schema", "json_schema": {"name": "output", "strict": True, "schema": schema}},
        "provider": {"require_parameters": True},  # only route to providers that enforce the schema
        "usage": {"include": True},
    }
    headers = {"Authorization": f"Bearer {api_key()}"}
    response = _retry(lambda: httpx.post(URL, json=body, headers=headers, timeout=TIMEOUT).raise_for_status())
    data = response.json()
    return _parse(data["choices"][0]["message"]["content"]), data.get("usage", {})


def chat(model: str, messages: list[dict], tools: list[dict]) -> tuple[dict, dict]:
    """One assistant turn with tools (OpenAI format). Returns (assistant message, usage with `cost` in USD).

    The model's default reasoning setting: an agent may need it, and not every provider accepts turning it off."""
    body = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "provider": {"require_parameters": True},  # only providers that support tool calling
        "usage": {"include": True},
    }
    headers = {"Authorization": f"Bearer {api_key()}"}
    response = _retry(lambda: httpx.post(URL, json=body, headers=headers, timeout=TIMEOUT).raise_for_status())
    data = response.json()
    if "choices" not in data:  # OpenRouter reports provider failures in a 200 body
        raise RuntimeError(f"{model}: {data.get('error', data)}")
    return data["choices"][0]["message"], data.get("usage", {})
