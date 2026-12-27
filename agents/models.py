"""Data models shared across the Phase 2 agent framework."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ServerConfig:
    """Configuration for a standalone stdio MCP server."""

    name: str
    script: str
    description: str = ""


@dataclass(frozen=True)
class ToolSpec:
    """Metadata for a single MCP tool discovered via tools/list."""

    server: str
    name: str
    description: str
    input_schema: dict[str, Any] = field(default_factory=dict)

    def to_prompt_dict(self) -> dict[str, Any]:
        return {
            "server": self.server,
            "name": self.name,
            "description": self.description,
            "parameters": self.input_schema.get("properties", {}),
            "required": self.input_schema.get("required", []),
        }


@dataclass(frozen=True)
class PlanStep:
    """A single planned subtask produced by TaskPlanner."""

    step_id: int
    title: str
    goal: str
    preferred_server: str | None = None


@dataclass(frozen=True)
class ToolCall:
    """A concrete MCP tool invocation chosen by ToolSelector."""

    server: str
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    reason: str = ""


@dataclass
class ToolResult:
    """Normalized outcome of calling an MCP tool."""

    server: str
    tool_name: str
    arguments: dict[str, Any]
    ok: bool
    data: Any
    error: str | None = None


@dataclass
class AgentTraceStep:
    """One executed step pairing the plan item, tool call, and tool result."""

    step: PlanStep
    tool_call: ToolCall
    tool_result: ToolResult


@dataclass
class AgentResult:
    """Final output returned by DevelopmentAgent.run_task()."""

    task: str
    backend: str
    available_tools: list[str]
    plan: list[PlanStep]
    trace: list[AgentTraceStep]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
