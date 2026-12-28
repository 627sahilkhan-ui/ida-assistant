"""Stdio JSON-RPC 2.0 client and multi-server manager for Phase 1 MCP servers.

Communicates directly over stdin/stdout using the standard MCP protocol
(initialize -> notifications/initialized -> tools/list -> tools/call). This
avoids pulling in jsonschema/rpds-py native DLLs on restricted Windows setups
while remaining 100% compatible with any stdio MCP server.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from agents.models import ServerConfig, ToolResult, ToolSpec

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "mcp_servers.json"
MCP_PROTOCOL_VERSION = "2024-11-05"


def load_server_configs(config_path: Path | None = None) -> list[ServerConfig]:
    """Load configured MCP servers from config/mcp_servers.json."""
    path = config_path or DEFAULT_CONFIG_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))
    configs: list[ServerConfig] = []
    for entry in raw.get("servers", []):
        configs.append(
            ServerConfig(
                name=entry["name"],
                script=entry["script"],
                description=entry.get("description", ""),
            )
        )
    return configs


def _extract_mcp_payload(result: dict[str, Any]) -> tuple[bool, Any, str | None]:
    """Normalize MCP tools/call result into (ok, data, error)."""
    is_error = bool(result.get("isError", False))
    content = result.get("content") or []
    structured = result.get("structuredContent")

    data: Any
    if content:
        # Join text blocks if multiple, or parse JSON when single block is valid JSON.
        text_parts = [
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        if len(text_parts) == 1:
            try:
                data = json.loads(text_parts[0])
            except (json.JSONDecodeError, TypeError):
                data = text_parts[0]
        elif text_parts:
            data = "\n".join(text_parts)
        else:
            data = content
    elif isinstance(structured, dict) and "result" in structured:
        # FastMCP wraps empty list results in structuredContent.result
        data = structured["result"]
    elif structured is not None:
        data = structured
    else:
        data = None

    # Surface server-level tool errors cleanly (e.g. {"error": "..."} or [{"error": "..."}]).
    error_message: str | None = None
    if is_error:
        error_message = str(data)
    elif isinstance(data, dict) and "error" in data and len(data) <= 3:
        error_message = str(data["error"])
    elif (
        isinstance(data, list)
        and len(data) == 1
        and isinstance(data[0], dict)
        and "error" in data[0]
        and len(data[0]) == 1
    ):
        error_message = str(data[0]["error"])

    return (error_message is None), data, error_message


class StdioMCPClient:
    """Async client connected to a single stdio MCP server subprocess."""

    def __init__(
        self,
        config: ServerConfig,
        *,
        python_executable: str | None = None,
        cwd: Path | None = None,
        env_overrides: dict[str, str] | None = None,
        request_timeout: float = 30.0,
    ) -> None:
        self.config = config
        self.python_executable = python_executable or sys.executable
        self.cwd = cwd or PROJECT_ROOT
        self.env_overrides = env_overrides or {}
        self.request_timeout = request_timeout
        self._proc: asyncio.subprocess.Process | None = None
        self._next_id = 1
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Spawn the server subprocess and complete the MCP handshake."""
        if self._proc is not None and self._proc.returncode is None:
            return

        script_path = Path(self.config.script)
        if not script_path.is_absolute():
            script_path = (self.cwd / script_path).resolve()
        if not script_path.is_file():
            raise FileNotFoundError(f"MCP server script not found: {script_path}")

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env.update(self.env_overrides)

        self._proc = await asyncio.create_subprocess_exec(
            self.python_executable,
            str(script_path),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(self.cwd),
            env=env,
        )

        init_result = await self._request(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "ida-assistant-agent", "version": "0.2.0"},
            },
        )
        if "error" in init_result:
            await self.close()
            raise RuntimeError(
                f"Failed to initialize MCP server '{self.config.name}': {init_result['error']}"
            )

        await self._notify("notifications/initialized")

    async def list_tools(self) -> list[ToolSpec]:
        """Query tools/list and return normalized ToolSpec entries."""
        response = await self._request("tools/list", {})
        if "error" in response:
            raise RuntimeError(
                f"tools/list failed on '{self.config.name}': {response['error']}"
            )
        tools_raw = (response.get("result") or {}).get("tools", [])
        return [
            ToolSpec(
                server=self.config.name,
                name=item["name"],
                description=(item.get("description") or "").strip(),
                input_schema=item.get("inputSchema") or {},
            )
            for item in tools_raw
        ]

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> ToolResult:
        """Invoke a single tool on this MCP server."""
        args = arguments or {}
        try:
            response = await self._request(
                "tools/call",
                {"name": tool_name, "arguments": args},
            )
        except (asyncio.TimeoutError, RuntimeError, OSError) as exc:
            return ToolResult(
                server=self.config.name,
                tool_name=tool_name,
                arguments=args,
                ok=False,
                data=None,
                error=str(exc),
            )

        if "error" in response:
            return ToolResult(
                server=self.config.name,
                tool_name=tool_name,
                arguments=args,
                ok=False,
                data=response["error"],
                error=str(response["error"]),
            )

        ok, data, error_message = _extract_mcp_payload(response.get("result") or {})
        return ToolResult(
            server=self.config.name,
            tool_name=tool_name,
            arguments=args,
            ok=ok,
            data=data,
            error=error_message,
        )

    async def close(self) -> None:
        """Terminate the subprocess and close its stdio transports cleanly."""
        if self._proc is None:
            return
        if self._proc.stdin is not None:
            self._proc.stdin.close()
        if self._proc.returncode is None:
            self._proc.terminate()
            try:
                await asyncio.wait_for(self._proc.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                self._proc.kill()
                await self._proc.wait()
        # Explicitly close underlying proactor pipe transports to avoid
        # ResourceWarning / ValueError during interpreter shutdown on Windows.
        transport = getattr(self._proc, "_transport", None)
        if transport is not None:
            transport.close()
        self._proc = None

    async def _notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        assert self._proc is not None and self._proc.stdin is not None
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        line = json.dumps(payload) + "\n"
        self._proc.stdin.write(line.encode("utf-8"))
        await self._proc.stdin.drain()

    async def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
                raise RuntimeError(f"MCP server '{self.config.name}' is not running")

            req_id = self._next_id
            self._next_id += 1
            payload = {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
                "params": params,
            }
            self._proc.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
            await self._proc.stdin.drain()

            return await asyncio.wait_for(
                self._read_response(req_id),
                timeout=self.request_timeout,
            )

    async def _read_response(self, expected_id: int) -> dict[str, Any]:
        assert self._proc is not None and self._proc.stdout is not None
        while True:
            raw_line = await self._proc.stdout.readline()
            if not raw_line:
                stderr_text = ""
                if self._proc.stderr is not None:
                    err_bytes = await self._proc.stderr.read()
                    stderr_text = err_bytes.decode("utf-8", errors="replace").strip()
                raise RuntimeError(
                    f"MCP server '{self.config.name}' exited unexpectedly. {stderr_text[:400]}"
                )
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("{"):
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") == expected_id:
                return message


class MCPManager:
    """Manages multiple stdio MCP servers behind one unified tool surface."""

    def __init__(
        self,
        configs: list[ServerConfig] | None = None,
        *,
        server_names: list[str] | None = None,
        cwd: Path | None = None,
        request_timeout: float = 30.0,
    ) -> None:
        all_configs = configs if configs is not None else load_server_configs()
        if server_names:
            wanted = {name.strip().lower() for name in server_names if name.strip()}
            all_configs = [cfg for cfg in all_configs if cfg.name.lower() in wanted]

        self.configs = all_configs
        self.cwd = cwd or PROJECT_ROOT
        self.request_timeout = request_timeout
        self._clients: dict[str, StdioMCPClient] = {}
        self._tools: dict[str, ToolSpec] = {}

    async def __aenter__(self) -> MCPManager:
        await self.connect_all()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close_all()

    async def connect_all(self) -> list[ToolSpec]:
        """Start every configured MCP server and collect their tool schemas."""
        self._tools.clear()
        for cfg in self.configs:
            client = StdioMCPClient(
                cfg,
                cwd=self.cwd,
                request_timeout=self.request_timeout,
            )
            await client.start()
            self._clients[cfg.name] = client
            for tool in await client.list_tools():
                self._tools[tool.name] = tool
        return list(self._tools.values())

    async def close_all(self) -> None:
        """Stop all running MCP server subprocesses."""
        for client in list(self._clients.values()):
            await client.close()
        self._clients.clear()

    def list_tools(self) -> list[ToolSpec]:
        """Return all discovered tools across connected servers."""
        return list(self._tools.values())

    def get_tool(self, tool_name: str) -> ToolSpec | None:
        return self._tools.get(tool_name)

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> ToolResult:
        """Route a tool call to the server that owns tool_name."""
        spec = self._tools.get(tool_name)
        if spec is None:
            return ToolResult(
                server="unknown",
                tool_name=tool_name,
                arguments=arguments or {},
                ok=False,
                data=None,
                error=f"Unknown MCP tool: {tool_name}",
            )
        client = self._clients.get(spec.server)
        if client is None:
            return ToolResult(
                server=spec.server,
                tool_name=tool_name,
                arguments=arguments or {},
                ok=False,
                data=None,
                error=f"Server '{spec.server}' is not connected",
            )
        return await client.call_tool(tool_name, arguments)
