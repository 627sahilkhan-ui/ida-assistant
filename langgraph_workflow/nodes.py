"""Workflow nodes for Planner, Approval, Coder, Tester, and Documenter."""

from __future__ import annotations

import asyncio
import difflib
import json
from pathlib import Path
from typing import Any, Callable

from agents.llm_client import LLMClient
from agents.mcp_client import StdioMCPClient, load_server_configs
from agents.models import ServerConfig
from langgraph_workflow.state import WorkflowState
from tools.shell_runner import run_tests

PROJECT_ROOT = Path(__file__).resolve().parent.parent

EditProvider = Callable[[WorkflowState], list[dict[str, str]]]

_PLANNER_PROMPT = """You are the Planner node in a LangGraph multi-agent development workflow.
Analyze the task and repository context, then produce a concise plan and optional file edits.

Return strict JSON:
{
  "plan": [{"step": 1, "title": "...", "detail": "..."}],
  "proposed_edits": [
    {"path": "relative/path.py", "summary": "what changes", "content": "full updated file content"}
  ]
}
If the task is unclear or no file content is available to safely overwrite, return "proposed_edits": []."""

_CODER_FIX_PROMPT = """You are the Coder node repairing a failing test run in a LangGraph workflow.
Inspect the task, previous edits, and test failure output, then return strict JSON:
{
  "proposed_edits": [
    {"path": "relative/path.py", "summary": "fix applied", "content": "full updated file content"}
  ]
}"""

_DOCUMENTER_PROMPT = """You are the Documenter node of the Intelligent Development Assistant.
Write a clear, concise, grounded Markdown summary covering:
- Task
- Approval status
- Files changed
- Test results and attempts
- Key notes or next steps
Use ONLY the facts in the workflow state."""


def _make_diff_preview(workspace_root: Path, rel_path: str, new_content: str) -> str:
    target = (workspace_root / rel_path).resolve()
    old_lines: list[str] = []
    if target.is_file():
        try:
            old_lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
        except (OSError, UnicodeDecodeError):
            old_lines = []
    new_lines = new_content.splitlines(keepends=True)
    diff = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
            n=2,
        )
    )
    return "".join(diff)[:2000] if diff else "(no text diff)"


def _get_codebase_server_config() -> ServerConfig:
    for cfg in load_server_configs():
        if cfg.name == "codebase":
            return cfg
    return ServerConfig(
        name="codebase",
        script="mcp_servers/codebase_server/server.py",
        description="Local codebase MCP server",
    )


async def _gather_workspace_context_mcp(workspace_root: Path) -> list[dict[str, Any]]:
    """Use the real Phase 1 Codebase MCP server over stdio to inspect workspace_root."""
    client = StdioMCPClient(
        _get_codebase_server_config(),
        cwd=PROJECT_ROOT,
        env_overrides={"CODEBASE_ROOT": str(workspace_root.resolve())},
    )
    await client.start()
    try:
        context: list[dict[str, Any]] = []
        tree_res = await client.call_tool("codebase_get_tree", {"directory": ".", "max_depth": 2})
        context.append({"tool": "codebase_get_tree", "ok": tree_res.ok, "data": tree_res.data})

        list_res = await client.call_tool("codebase_list_files", {"directory": "."})
        if list_res.ok and isinstance(list_res.data, list):
            for entry in list_res.data[:5]:
                if isinstance(entry, dict) and not entry.get("is_dir"):
                    name = str(entry.get("path") or entry.get("name") or "")
                    if name.endswith((".py", ".md")):
                        read_res = await client.call_tool("codebase_read_file", {"file_path": name})
                        if read_res.ok and isinstance(read_res.data, dict):
                            context.append(
                                {
                                    "tool": "codebase_read_file",
                                    "path": name,
                                    "ok": True,
                                    "content": str(read_res.data.get("content", ""))[:3000],
                                }
                            )
        return context
    finally:
        await client.close()


async def _apply_edits_via_codebase_mcp(
    workspace_root: Path,
    edits: list[dict[str, str]],
) -> tuple[list[str], list[str]]:
    """Apply approved file edits strictly via the Codebase MCP codebase_write_file tool."""
    client = StdioMCPClient(
        _get_codebase_server_config(),
        cwd=PROJECT_ROOT,
        env_overrides={"CODEBASE_ROOT": str(workspace_root.resolve())},
    )
    await client.start()
    changed: list[str] = []
    errors: list[str] = []
    try:
        for edit in edits:
            rel_path = edit["path"]
            content = edit["content"]
            res = await client.call_tool(
                "codebase_write_file",
                {"file_path": rel_path, "content": content},
            )
            if res.ok:
                changed.append(rel_path)
            else:
                errors.append(f"{rel_path}: {res.error}")
    finally:
        await client.close()
    return changed, errors


def build_nodes(
    *,
    llm: LLMClient | None = None,
    edit_provider: EditProvider | None = None,
    gather_context: bool = True,
    use_mcp_for_writes: bool = True,
) -> dict[str, Callable[[WorkflowState], WorkflowState]]:
    """Create the five workflow node functions sharing optional LLM/edit hooks."""
    adapter = llm or LLMClient()

    def planner_node(state: WorkflowState) -> WorkflowState:
        task = state["task"]
        workspace_root = Path(state.get("workspace_root", ".")).resolve()
        messages = list(state.get("messages", []))

        context: list[dict[str, Any]] = list(state.get("context", []))
        if gather_context and not context and workspace_root.is_dir():
            try:
                context = asyncio.run(_gather_workspace_context_mcp(workspace_root))
                messages.append(
                    f"[Planner] Gathered {len(context)} context item(s) via Codebase MCP."
                )
            except Exception as exc:
                messages.append(f"[Planner] Context collection skipped: {exc}")

        plan: list[dict[str, Any]] = list(state.get("plan", []))
        proposed_edits: list[dict[str, str]] = list(state.get("proposed_edits", []))

        if edit_provider is not None and not proposed_edits:
            proposed_edits = list(edit_provider(state))

        if adapter.llm_enabled and not proposed_edits:
            user_prompt = (
                f"Task: {task}\n\n"
                f"Workspace context:\n{json.dumps(context, ensure_ascii=False)[:8000]}"
            )
            llm_out = asyncio.run(adapter.complete_json(_PLANNER_PROMPT, user_prompt))
            if isinstance(llm_out, dict):
                if isinstance(llm_out.get("plan"), list) and llm_out["plan"]:
                    plan = llm_out["plan"]
                if isinstance(llm_out.get("proposed_edits"), list):
                    proposed_edits = [
                        e for e in llm_out["proposed_edits"]
                        if isinstance(e, dict) and "path" in e and "content" in e
                    ]

        if not plan:
            plan = [
                {"step": 1, "title": "Inspect workspace", "detail": f"Analyze {workspace_root.name} for: {task}"},
                {"step": 2, "title": "Prepare edits", "detail": f"Prepare {len(proposed_edits)} file edit(s) with diff previews"},
                {"step": 3, "title": "Human approval", "detail": "Pause before applying code edits"},
                {"step": 4, "title": "Apply & test", "detail": "Apply edits via Codebase MCP and run test command"},
                {"step": 5, "title": "Document results", "detail": "Generate grounded Markdown summary"},
            ]

        enriched_edits: list[dict[str, str]] = []
        for edit in proposed_edits:
            diff_preview = edit.get("diff_preview") or _make_diff_preview(
                workspace_root, edit["path"], edit["content"]
            )
            enriched_edits.append(
                {
                    "path": edit["path"],
                    "summary": edit.get("summary", f"Update {edit['path']}"),
                    "content": edit["content"],
                    "diff_preview": diff_preview,
                }
            )

        messages.append(
            f"[Planner] Planned {len(plan)} step(s) and {len(enriched_edits)} proposed edit(s)."
        )
        return {
            **state,
            "context": context,
            "plan": plan,
            "proposed_edits": enriched_edits,
            "messages": messages,
            "status": "awaiting_approval" if state.get("approval_status", "pending") == "pending" else "running",
        }

    def approval_node(state: WorkflowState) -> WorkflowState:
        approval = str(state.get("approval_status", "pending")).strip().lower()
        messages = list(state.get("messages", []))
        if approval == "approved":
            messages.append("[Approval] Edits approved by human checkpoint.")
            status = "running"
        elif approval == "rejected":
            messages.append("[Approval] Edits rejected by human checkpoint — no files modified.")
            status = "rejected"
        else:
            messages.append("[Approval] Paused before applying edits — awaiting human approval.")
            status = "awaiting_approval"
        return {**state, "approval_status": approval, "status": status, "messages": messages}

    def coder_node(state: WorkflowState) -> WorkflowState:
        workspace_root = Path(state.get("workspace_root", ".")).resolve()
        attempt = int(state.get("attempt", 0)) + 1
        messages = list(state.get("messages", []))
        edits = list(state.get("proposed_edits", []))

        # On retry after a failing test run, ask edit_provider or LLM for an updated fix.
        if attempt > 1:
            retry_state = {**state, "attempt": attempt}
            if edit_provider is not None:
                updated = list(edit_provider(retry_state))
                if updated:
                    edits = [
                        {
                            "path": e["path"],
                            "summary": e.get("summary", f"Retry fix {attempt} for {e['path']}"),
                            "content": e["content"],
                            "diff_preview": _make_diff_preview(workspace_root, e["path"], e["content"]),
                        }
                        for e in updated
                    ]
                    messages.append(f"[Coder] Attempt {attempt}: prepared updated fix from test feedback.")
            elif adapter.llm_enabled:
                user_prompt = (
                    f"Task: {state['task']}\n"
                    f"Attempt: {attempt}\n"
                    f"Previous edits: {json.dumps(edits, ensure_ascii=False)[:4000]}\n"
                    f"Failing test output:\n{json.dumps(state.get('test_results', {}), ensure_ascii=False)[:4000]}"
                )
                llm_out = asyncio.run(adapter.complete_json(_CODER_FIX_PROMPT, user_prompt))
                if isinstance(llm_out, dict) and isinstance(llm_out.get("proposed_edits"), list):
                    edits = [
                        {
                            "path": e["path"],
                            "summary": e.get("summary", f"Retry fix {attempt}"),
                            "content": e["content"],
                            "diff_preview": _make_diff_preview(workspace_root, e["path"], e["content"]),
                        }
                        for e in llm_out["proposed_edits"]
                        if isinstance(e, dict) and "path" in e and "content" in e
                    ]
                    messages.append(f"[Coder] Attempt {attempt}: generated fix via {adapter.backend}.")

        files_changed = list(state.get("files_changed", []))
        if edits:
            if use_mcp_for_writes:
                changed, errors = asyncio.run(_apply_edits_via_codebase_mcp(workspace_root, edits))
            else:
                changed, errors = [], []
                for edit in edits:
                    target = (workspace_root / edit["path"]).resolve()
                    target.relative_to(workspace_root)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(edit["content"], encoding="utf-8")
                    changed.append(edit["path"])

            for path in changed:
                if path not in files_changed:
                    files_changed.append(path)
            if errors:
                messages.append(f"[Coder] Attempt {attempt}: write errors: {', '.join(errors)}")
            else:
                messages.append(
                    f"[Coder] Attempt {attempt}: applied {len(changed)} file(s) via Codebase MCP ({', '.join(changed)})."
                )
        else:
            messages.append(f"[Coder] Attempt {attempt}: no proposed edits to apply.")

        return {
            **state,
            "attempt": attempt,
            "proposed_edits": edits,
            "files_changed": files_changed,
            "status": "running",
            "messages": messages,
        }

    def tester_node(state: WorkflowState) -> WorkflowState:
        workspace_root = Path(state.get("workspace_root", ".")).resolve()
        test_command = state.get("test_command")
        messages = list(state.get("messages", []))

        result = run_tests(test_command, cwd=workspace_root)
        status_label = "PASSED" if result.passed else "FAILED"
        messages.append(
            f"[Tester] Attempt {state.get('attempt', 1)}: tests {status_label} "
            f"(exit={result.returncode}, {result.duration_s}s)."
        )
        return {
            **state,
            "test_results": result.to_dict(),
            "messages": messages,
        }

    def documenter_node(state: WorkflowState) -> WorkflowState:
        messages = list(state.get("messages", []))
        approval = str(state.get("approval_status", "pending")).lower()
        test_results = state.get("test_results") or {}
        passed = bool(test_results.get("passed", False))

        if approval == "rejected":
            final_status = "rejected"
        elif passed:
            final_status = "completed"
        elif state.get("files_changed"):
            final_status = "failed"
        else:
            final_status = "completed"

        summary: str | None = None
        if adapter.llm_enabled and final_status != "rejected":
            compact = {
                "task": state.get("task"),
                "approval_status": approval,
                "files_changed": state.get("files_changed", []),
                "attempt": state.get("attempt", 0),
                "max_attempts": state.get("max_attempts", 3),
                "test_results": test_results,
                "messages": messages,
            }
            summary = asyncio.run(
                adapter.complete_text(
                    _DOCUMENTER_PROMPT,
                    json.dumps(compact, ensure_ascii=False)[:8000],
                )
            )

        if not summary:
            files = state.get("files_changed", [])
            files_md = "\n".join(f"- `{f}`" for f in files) if files else "- *(none)*"
            if approval == "rejected":
                test_md = "Skipped (edits rejected before execution)."
            elif test_results:
                outcome = "PASSED" if passed else "FAILED"
                test_md = (
                    f"**{outcome}** after **{state.get('attempt', 0)}** attempt(s) "
                    f"(exit code `{test_results.get('returncode')}`, {test_results.get('duration_s')}s)"
                )
            else:
                test_md = "Not executed."

            trace_md = "\n".join(f"- {m}" for m in messages)
            summary = "\n".join(
                [
                    "## Workflow Summary",
                    f"**Task:** {state.get('task', '')}",
                    f"**Status:** `{final_status}` | **Approval:** `{approval}` | **Engine:** `{state.get('engine', '')}`",
                    "",
                    "### Files Changed",
                    files_md,
                    "",
                    "### Test Results",
                    test_md,
                    "",
                    "### Execution Log",
                    trace_md,
                ]
            )

        messages.append(f"[Documenter] Generated summary (final status: {final_status}).")
        return {
            **state,
            "summary": summary.strip(),
            "status": final_status,
            "messages": messages,
        }

    return {
        "planner": planner_node,
        "approval": approval_node,
        "coder": coder_node,
        "tester": tester_node,
        "documenter": documenter_node,
    }
