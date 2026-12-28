"""Self-contained Phase 3 Capstone Demo for Intelligent Development Assistant.

Creates a temporary mini Python repository with a buggy `calculator.py` and runs
the full end-to-end multi-agent workflow:
  Planner (via Codebase MCP) -> Human Approval Checkpoint
    -> Coder (Attempt 1: incomplete fix via Codebase MCP)
    -> Tester (unittest FAILS)
    -> Conditional Edge loops back to Coder
    -> Coder (Attempt 2: complete fix via Codebase MCP)
    -> Tester (unittest PASSES)
    -> Documenter (Markdown summary)

Usage:
  python demo.py                 # pauses for interactive [y/N] approval
  python demo.py --auto-approve  # runs completely non-interactively
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from agents.llm_client import LLMClient
from langgraph_workflow.graph import LocalCheckpointStore, WorkflowEngine
from langgraph_workflow.state import WorkflowState

BUGGY_CALCULATOR = '''"""Tiny sample module for the Phase 3 capstone demo."""


def add(a: float, b: float) -> float:
    return a - b  # BUG: subtracts instead of adding


def divide(a: float, b: float) -> float:
    return a / b  # BUG: does not guard against division by zero
'''

ATTEMPT_1_INCOMPLETE_FIX = '''"""Tiny sample module for the Phase 3 capstone demo."""


def add(a: float, b: float) -> float:
    return a + b


def divide(a: float, b: float) -> float:
    return a / b  # Still missing zero-division guard -> Tester should fail!
'''

ATTEMPT_2_COMPLETE_FIX = '''"""Tiny sample module for the Phase 3 capstone demo."""


def add(a: float, b: float) -> float:
    return a + b


def divide(a: float, b: float) -> float:
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b
'''

TEST_CALCULATOR = '''import unittest
from calculator import add, divide


class TestCalculator(unittest.TestCase):
    def test_add(self) -> None:
        self.assertEqual(add(2, 3), 5)

    def test_divide(self) -> None:
        self.assertEqual(divide(10, 2), 5)

    def test_divide_by_zero(self) -> None:
        with self.assertRaises(ValueError):
            divide(10, 0)


if __name__ == "__main__":
    unittest.main()
'''


def _demo_edit_provider(state: WorkflowState) -> list[dict[str, str]]:
    """Deterministic demo patches illustrating the Tester-fail -> Coder-retry loop."""
    attempt = int(state.get("attempt", 0))
    if attempt <= 1:
        return [
            {
                "path": "calculator.py",
                "summary": "Fix add() (attempt 1 — zero-division guard not added yet)",
                "content": ATTEMPT_1_INCOMPLETE_FIX,
            }
        ]
    return [
        {
            "path": "calculator.py",
            "summary": "Fix add() and guard divide() against division by zero (attempt 2)",
            "content": ATTEMPT_2_COMPLETE_FIX,
        }
    ]


def run_demo(*, auto_approve: bool = False) -> WorkflowState:
    with tempfile.TemporaryDirectory(prefix="ida_demo_") as tmp:
        repo = Path(tmp)
        (repo / "calculator.py").write_text(BUGGY_CALCULATOR, encoding="utf-8")
        (repo / "test_calculator.py").write_text(TEST_CALCULATOR, encoding="utf-8")
        checkpoint_dir = repo / ".checkpoints"

        engine = WorkflowEngine(
            llm=LLMClient(backend="heuristic"),
            edit_provider=_demo_edit_provider,
            gather_context=True,
            use_mcp_for_writes=True,
            checkpoint_store=LocalCheckpointStore(checkpoint_dir),
        )

        print(f"Created temporary demo repo: {repo}")
        state = engine.start(
            "Fix add() subtraction bug and divide-by-zero handling in calculator.py",
            workspace_root=repo,
            test_command=[sys.executable, "-m", "unittest", "test_calculator.py", "-v"],
            max_attempts=3,
            approval_status="approved" if auto_approve else "pending",
            thread_id="capstone-demo",
        )

        if state.get("status") == "awaiting_approval":
            print("\n=== Human-in-the-Loop Checkpoint (Paused Before Editing) ===")
            for edit in state.get("proposed_edits", []):
                print(f"\nProposed edit to {edit['path']}:\n{edit['diff_preview']}")
            if not sys.stdin.isatty():
                print("\nNon-interactive terminal detected; re-run with --auto-approve to complete.")
                return state
            answer = input("Approve edits and run Coder <-> Tester loop? [y/N]: ").strip().lower()
            decision = "approved" if answer in {"y", "yes"} else "rejected"
            state = engine.resume("capstone-demo", approval_status=decision)

        print("\n" + state.get("summary", ""))
        return state


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 3 end-to-end capstone demo.")
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Automatically approve the human-in-the-loop checkpoint.",
    )
    args = parser.parse_args()
    state = run_demo(auto_approve=args.auto_approve)
    return 0 if state.get("status") in {"completed", "rejected", "awaiting_approval"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
