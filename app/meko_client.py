"""Minimal MCP-over-HTTPS client for Meko Cloud (standard library only).

The API key is read from the environment by the caller and is only ever sent
to the configured Meko MCP endpoint as a Bearer token. It is never logged.
"""
from __future__ import annotations

import json
import urllib.request
import urllib.error
from typing import Any


class MekoError(RuntimeError):
    pass


class MekoClient:
    def __init__(self, api_key: str, datapack_id: str,
                 url: str = "https://mcp.mekodata.ai/mcp", timeout: int = 30):
        if not api_key or not datapack_id:
            raise ValueError("MEKO_API_KEY and MEKO_DATAPACK_ID are required")
        self.api_key = api_key
        self.datapack_id = datapack_id
        self.url = url
        self.timeout = timeout
        self._session_id: str | None = None
        self._next_id = 1
        self._initialized = False

    def _post(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "studytrace-contextcon/1.0",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        req = urllib.request.Request(
            self.url, data=json.dumps(payload).encode("utf-8"),
            headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self._session_id = sid
                raw = resp.read().decode("utf-8", "replace").strip()
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:500]
            raise MekoError(f"Meko HTTP {e.code}: {body}") from e
        except urllib.error.URLError as e:
            raise MekoError(f"Cannot reach Meko: {e.reason}") from e
        if not raw:
            return None
        # Streamable HTTP servers may answer with SSE frames.
        if raw.startswith("event:") or "\ndata:" in raw or raw.startswith("data:"):
            messages = []
            for line in raw.splitlines():
                if line.startswith("data:"):
                    chunk = line[5:].strip()
                    if chunk and chunk != "[DONE]":
                        messages.append(json.loads(chunk))
            if not messages:
                return None
            return messages[-1]
        return json.loads(raw)

    def _rpc(self, method: str, params: dict[str, Any] | None = None,
             notification: bool = False) -> Any:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notification:
            payload["id"] = self._next_id
            self._next_id += 1
        result = self._post(payload)
        if notification:
            return None
        if not result:
            raise MekoError(f"Empty response for {method}")
        if "error" in result:
            raise MekoError(f"{method} failed: {result['error']}")
        return result.get("result", result)

    def initialize(self) -> None:
        if self._initialized:
            return
        self._rpc("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "studytrace", "version": "1.0.0"},
        })
        self._rpc("notifications/initialized", {}, notification=True)
        self._initialized = True

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        self.initialize()
        args = dict(arguments)
        args.setdefault("datapack_id", self.datapack_id)
        result = self._rpc("tools/call", {"name": name, "arguments": args})
        if isinstance(result, dict) and result.get("isError"):
            raise MekoError(f"Meko tool {name} returned an error: {result}")
        return result


def extract_texts(value: Any) -> list[str]:
    """Collect every string in a nested MCP result, for tolerant parsing."""
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            out.extend(extract_texts(v))
    elif isinstance(value, list):
        for v in value:
            out.extend(extract_texts(v))
    return out


def find_first(value: Any, keys: set[str]) -> Any:
    if isinstance(value, dict):
        for k, v in value.items():
            if k in keys and v:
                return v
        for v in value.values():
            found = find_first(v, keys)
            if found:
                return found
    elif isinstance(value, list):
        for v in value:
            found = find_first(v, keys)
            if found:
                return found
    return None
