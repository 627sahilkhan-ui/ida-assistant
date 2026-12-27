"""ReAct-style plan-and-execute agent loop orchestrating Phase 1 MCP servers."""

from __future__ import annotations

import json
from typing import Any

from agents.llm_client import LLMClient
from agents.mcp_client import MCPManager
from agents.models import AgentResult, AgentTraceStep, ToolResult
from agents.planner import TaskPlanner
from agents.tool_selector import ToolSelector

_SYNTH_SYSTEM_PROMPT = """You are the Intelligent Development Assistant.
Write a clear, concise, grounded markdown answer to the user's task using ONLY
the tool results provided below. Highlight any errors or unconfigured services
honestly without fabricating missing data."""


def _format_value_preview(data: Any, max_chars: int = 320) -> str:
    if isinstance(data, list):
        if not data:
            return "No items returned (`[]`)."
        lines: list[str] = []
        for item in data[:5]:
            if isinstance(item, dict):
                if "title" in item and "number" in item:
                    lines.append(f"  - `#{item['number']}` {item['title']} ({item.get('state', '')})")
                elif "sha" in item and "message" in item:
                    lines.append(f"  - `{str(item['sha'])[:8]}` {item['message']} — {item.get('author', '')}")
                elif "path" in item and "line" in item:
                    lines.append(f"  - `{item['path']}:{item['line']}` — {str(item.get('match', ''))[:100]}")
                elif "name" in item and "path" in item:
                    kind = "dir" if item.get("is_dir") else f"{item.get('size', '?')} B"
                    lines.append(f"  - `{item['path']}` ({kind})")
                else:
                    lines.append(f"  - {json.dumps(item, ensure_ascii=False)[:140]}")
            else:
                lines.append(f"  - {str(item)[:140]}")
        if len(data) > 5:
            lines.append(f"  - ...and {len(data) - 5} more")
        return "\n".join(lines)

    if isinstance(data, dict):
        if "content" in data and isinstance(data["content"], str):
            snippet = data["content"].strip().splitlines()[:6]
            return f"Read `{data.get('path', data.get('url', ''))}` ({data.get('size', len(data['content']))} B):\n" + "\n".join(f"  > {line}" for line in snippet)
        if "children" in data:
            names = [c.get("name", "?") for c in data.get("children", [])]
            return f"Root entries ({len(names)}): {', '.join(f'`{n}`' for n in names[:15])}"
        return json.dumps(data, ensure_ascii=False)[:max_chars]

    return str(data)[:max_chars]


class DevelopmentAgent:
    """High-level Phase 2 agent: inspect tools -> plan -> select & call -> synthesize."""

    def __init__(
        self,
        *,
        backend: str | None = None,
        llm: LLMClient | None = None,
        planner: TaskPlanner | None = None,
        tool_selector: ToolSelector | None = None,
    ) -> None:
        self.llm = llm or LLMClient(backend=backend)
        self.planner = planner or TaskPlanner(llm=self.llm)
        self.tool_selector = tool_selector or ToolSelector(llm=self.llm)

    async def run_with_manager(
        self,
        task: str,
        manager: MCPManager,
        *,
        max_steps: int = 6,
    ) -> AgentResult:
        """Run the full agent loop using an already-connected MCPManager."""
        available_tools = manager.list_tools()
        tool_names = [tool.name for tool in available_tools]

        plan = await self.planner.plan(task, available_tools, max_steps=max_steps)
        trace: list[AgentTraceStep] = []
        prior_results: list[ToolResult] = []
        seen_calls: set[tuple[str, str]] = set()

        for step in plan[:max_steps]:
            call = await self.tool_selector.select(step, task, available_tools, prior_results)
            if call is None:
                continue

            # Prevent redundant identical tool calls in the same run.
            signature = (call.tool_name, json.dumps(call.arguments, sort_keys=True))
            if signature in seen_calls:
                continue
            seen_calls.add(signature)

            result = await manager.call_tool(call.tool_name, call.arguments)
            trace.append(AgentTraceStep(step=step, tool_call=call, tool_result=result))
            prior_results.append(result)

        summary = await self._synthesize(task, trace)
        return AgentResult(
            task=task,
            backend=self.llm.backend,
            available_tools=tool_names,
            plan=plan,
            trace=trace,
            summary=summary,
        )

    async def run_task(
        self,
        task: str,
        *,
        server_names: list[str] | None = None,
        max_steps: int = 6,
        request_timeout: float = 30.0,
    ) -> AgentResult:
        """Connect to MCP servers, execute `task`, and cleanly shut them down."""
        async with MCPManager(
            server_names=server_names,
            request_timeout=request_timeout,
        ) as manager:
            return await self.run_with_manager(task, manager, max_steps=max_steps)

    async def _synthesize(self, task: str, trace: list[AgentTraceStep]) -> str:
        if self.llm.llm_enabled and trace:
            compact = [
                {
                    "step": item.step.title,
                    "tool": item.tool_call.tool_name,
                    "arguments": item.tool_call.arguments,
                    "ok": item.tool_result.ok,
                    "error": item.tool_result.error,
                    "data": item.tool_result.data,
                }
                for item in trace
            ]
            prompt = (
                f"Task: {task}\n\n"
                f"Tool Execution Trace:\n{json.dumps(compact, ensure_ascii=False)[:12000]}"
            )
            llm_answer = await self.llm.complete_text(_SYNTH_SYSTEM_PROMPT, prompt)
            if llm_answer:
                return llm_answer.strip()

        return self._synthesize_deterministic(task, trace)

    def _synthesize_deterministic(self, task: str, trace: list[AgentTraceStep]) -> str:
        lines = [
            f"### Task\n{task}",
            f"\n### Backend\n`{self.llm.backend}` (executed {len(trace)} tool call{'s' if len(trace) != 1 else ''})",
        ]
        if not trace:
            lines.append("\nNo MCP tool calls were executed.")
            return "\n".join(lines)

        lines.append("\n### Results")
        for idx, item in enumerate(trace, start=1):
            call = item.tool_call
            res = item.tool_result
            args_str = json.dumps(call.arguments) if call.arguments else "{}"
            status = "OK" if res.ok else "ERROR"
            lines.append(f"\n**{idx}. {item.step.title}** — `{call.tool_name}({args_str})` [{status}]")
            if res.ok:
                lines.append(_format_value_preview(res.data))
            else:
                lines.append(f"  - Error: `{res.error}`")
        return "\n".join(lines)
