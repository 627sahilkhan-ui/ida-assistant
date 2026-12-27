"""CLI entrypoint for Phase 2: Intelligent Development Assistant Agent Framework."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from agents.executor import DevelopmentAgent
from agents.mcp_client import MCPManager


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the Phase 2 MCP Agent Framework against your configured MCP servers."
    )
    parser.add_argument(
        "task",
        nargs="?",
        default="",
        help="Natural-language development task for the agent to execute.",
    )
    parser.add_argument(
        "--servers",
        default="",
        help="Comma-separated subset of MCP servers to connect (e.g. github,codebase,docs).",
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "heuristic", "gemini", "openai"),
        default=None,
        help="Planner/tool-selector backend (default: AGENT_BACKEND env var or auto).",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=6,
        help="Maximum number of planned tool steps to execute (default: 6).",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="Connect to the MCP servers, print all discovered tools, and exit.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print the full AgentResult as structured JSON.",
    )
    return parser.parse_args()


async def _async_main() -> int:
    args = _parse_args()
    server_names = [s.strip() for s in args.servers.split(",") if s.strip()] or None

    if args.list_tools:
        async with MCPManager(server_names=server_names) as manager:
            tools = manager.list_tools()
            if args.as_json:
                print(json.dumps([t.to_prompt_dict() for t in tools], indent=2))
            else:
                print(f"Discovered {len(tools)} MCP tools:")
                for tool in tools:
                    first_line = tool.description.splitlines()[0] if tool.description else ""
                    print(f"  [{tool.server}] {tool.name} — {first_line}")
        return 0

    task = args.task.strip()
    if not task:
        print("Provide a task string, or pass --list-tools to inspect available MCP tools.", file=sys.stderr)
        return 2

    agent = DevelopmentAgent(backend=args.backend)
    result = await agent.run_task(
        task,
        server_names=server_names,
        max_steps=max(1, args.max_steps),
    )
    if args.as_json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(result.summary)
    return 0


def main() -> int:
    return asyncio.run(_async_main())


if __name__ == "__main__":
    raise SystemExit(main())
