"""Single CLI entrypoint for the Intelligent Development Assistant (Phases 1–3).

Examples:
  # List all discovered MCP tools (18 tools across 4 servers)
  python main.py --list-tools

  # Phase 2 read-only agent mode (default)
  python main.py "Inspect GitHub repo metadata and recent commits" --servers github

  # Phase 3 multi-agent workflow (Planner -> Approval -> Coder <-> Tester -> Documenter)
  python main.py --workflow "Fix bug in app.py" --workspace path/to/repo --test-cmd "python -m unittest"

  # Resume a paused workflow checkpoint
  python main.py --resume <thread_id> --decision approved
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from agents.executor import DevelopmentAgent
from agents.llm_client import LLMClient
from agents.mcp_client import MCPManager
from langgraph_workflow.graph import WorkflowEngine
from tools.shell_runner import parse_command


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Intelligent Development Assistant — MCP + Agent Framework + LangGraph Workflow"
    )
    parser.add_argument("task", nargs="?", default="", help="Natural-language development task.")
    parser.add_argument(
        "--servers",
        default="",
        help="Comma-separated MCP servers for read-only agent mode (github,codebase,docs,jira).",
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "heuristic", "gemini", "openai"),
        default=None,
        help="LLM backend (default: AGENT_BACKEND env var or auto).",
    )
    parser.add_argument("--max-steps", type=int, default=6, help="Max Phase 2 agent steps (default: 6).")
    parser.add_argument("--list-tools", action="store_true", help="List all MCP tools and exit.")
    parser.add_argument("--workflow", action="store_true", help="Run the Phase 3 multi-agent workflow.")
    parser.add_argument("--workspace", default=".", help="Target workspace root for Phase 3 workflow.")
    parser.add_argument("--test-cmd", default="", help="Test command for the Phase 3 Tester node.")
    parser.add_argument("--max-attempts", type=int, default=3, help="Max Coder->Tester attempts (default: 3).")
    parser.add_argument("--thread-id", default="", help="Optional checkpoint thread ID.")
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Approve proposed edits automatically without prompting.",
    )
    parser.add_argument("--resume", default="", help="Resume a paused workflow by thread ID.")
    parser.add_argument(
        "--decision",
        choices=("approved", "rejected"),
        default="approved",
        help="Approval decision when using --resume (default: approved).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print output as JSON.")
    return parser.parse_args()


def _print_approval_preview(state: dict) -> None:
    print(f"\n=== Human Approval Checkpoint (thread: {state.get('thread_id')}) ===")
    edits = state.get("proposed_edits") or []
    if not edits:
        print("No file edits were proposed.")
        return
    for edit in edits:
        print(f"\nFile: {edit.get('path')} — {edit.get('summary', '')}")
        print(edit.get("diff_preview", ""))


def _run_workflow(args: argparse.Namespace) -> int:
    llm = LLMClient(backend=args.backend)
    engine = WorkflowEngine(llm=llm)

    if args.resume:
        final_state = engine.resume(args.resume, approval_status=args.decision)
    else:
        task = args.task.strip()
        if not task:
            print("Provide a task string with --workflow, or use --resume <thread_id>.", file=sys.stderr)
            return 2

        test_cmd = parse_command(args.test_cmd) if args.test_cmd.strip() else None
        initial_approval = "approved" if args.auto_approve else "pending"
        state = engine.start(
            task,
            workspace_root=Path(args.workspace),
            test_command=test_cmd,
            max_attempts=max(1, args.max_attempts),
            approval_status=initial_approval,
            thread_id=args.thread_id or None,
        )

        if state.get("status") == "awaiting_approval":
            _print_approval_preview(dict(state))
            if not sys.stdin.isatty():
                print(
                    f"\nPaused (non-interactive shell). Resume with:\n"
                    f"  python main.py --resume {state['thread_id']} --decision approved"
                )
                return 0
            answer = input("\nApply these edits and run tests? [y/N]: ").strip().lower()
            decision = "approved" if answer in {"y", "yes"} else "rejected"
            final_state = engine.resume(state["thread_id"], approval_status=decision)
        else:
            final_state = state

    if args.as_json:
        print(json.dumps(dict(final_state), indent=2, ensure_ascii=False))
    else:
        print(final_state.get("summary", ""))
    return 0 if final_state.get("status") in {"completed", "rejected"} else 1


async def _run_agent_or_list(args: argparse.Namespace) -> int:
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
        print("Provide a task string, pass --list-tools, or use --workflow.", file=sys.stderr)
        return 2

    agent = DevelopmentAgent(backend=args.backend)
    result = await agent.run_task(task, server_names=server_names, max_steps=max(1, args.max_steps))
    if args.as_json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(result.summary)
    return 0


def main() -> int:
    args = _parse_args()
    if args.workflow or args.resume:
        return _run_workflow(args)
    return asyncio.run(_run_agent_or_list(args))


if __name__ == "__main__":
    raise SystemExit(main())
