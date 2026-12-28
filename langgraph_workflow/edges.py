"""Conditional routing edges for the Phase 3 LangGraph multi-agent workflow."""

from __future__ import annotations

from typing import Literal

from langgraph_workflow.state import WorkflowState

PAUSE_NODE = "__pause__"


def route_after_approval(
    state: WorkflowState,
) -> Literal["coder", "documenter", "__pause__"]:
    """Route after the human-in-the-loop approval checkpoint."""
    approval = str(state.get("approval_status", "pending")).strip().lower()
    if approval == "approved":
        return "coder"
    if approval == "rejected":
        return "documenter"
    return PAUSE_NODE


def route_after_tests(state: WorkflowState) -> Literal["coder", "documenter"]:
    """If tests failed and attempts remain, loop back to Coder; otherwise document."""
    test_results = state.get("test_results") or {}
    if test_results.get("passed", False):
        return "documenter"
    attempt = int(state.get("attempt", 0))
    max_attempts = int(state.get("max_attempts", 3))
    if attempt < max_attempts:
        return "coder"
    return "documenter"
