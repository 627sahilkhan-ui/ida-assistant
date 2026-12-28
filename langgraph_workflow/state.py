"""Shared state definition for the Phase 3 LangGraph multi-agent workflow."""

from __future__ import annotations

from typing import Any, TypedDict

from tools.shell_runner import default_test_command


class WorkflowState(TypedDict, total=False):
    """State passed across Planner -> Approval -> Coder <-> Tester -> Documenter."""

    thread_id: str
    task: str
    workspace_root: str
    test_command: list[str]
    plan: list[dict[str, Any]]
    context: list[dict[str, Any]]
    proposed_edits: list[dict[str, str]]
    files_changed: list[str]
    test_results: dict[str, Any]
    approval_status: str  # "pending" | "approved" | "rejected"
    attempt: int
    max_attempts: int
    summary: str
    messages: list[str]
    status: str  # "planning" | "awaiting_approval" | "running" | "completed" | "rejected" | "failed"
    engine: str


def initial_state(
    task: str,
    *,
    thread_id: str = "default",
    workspace_root: str = ".",
    test_command: list[str] | None = None,
    max_attempts: int = 3,
    approval_status: str = "pending",
    proposed_edits: list[dict[str, str]] | None = None,
) -> WorkflowState:
    """Create a fresh WorkflowState with safe defaults."""
    return WorkflowState(
        thread_id=thread_id,
        task=task,
        workspace_root=workspace_root,
        test_command=list(test_command) if test_command else default_test_command(),
        plan=[],
        context=[],
        proposed_edits=list(proposed_edits) if proposed_edits else [],
        files_changed=[],
        test_results={},
        approval_status=approval_status,
        attempt=0,
        max_attempts=max(1, max_attempts),
        summary="",
        messages=[],
        status="planning",
        engine="",
    )
