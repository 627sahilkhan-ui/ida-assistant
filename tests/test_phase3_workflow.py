"""Tests for Phase 3 LangGraph workflow, guardrails, shell runner, and capstone demo."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

from agents.llm_client import LLMClient
from demo import run_demo
from langgraph_workflow.edges import PAUSE_NODE, route_after_approval, route_after_tests
from langgraph_workflow.graph import LocalCheckpointStore, WorkflowEngine
from langgraph_workflow.state import WorkflowState
from tools.shell_runner import run_tests


def _load_codebase_server(root: Path):
    spec = importlib.util.spec_from_file_location(
        f"codebase_server_test_{id(root)}",
        Path("mcp_servers/codebase_server/server.py").resolve(),
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CODEBASE_ROOT = root.resolve()
    mod.MAX_FILE_SIZE = 100
    mod.ALLOWED_EXTENSIONS = {".py", ".md"}
    return mod


class TestCodebaseWriteGuardrails(unittest.TestCase):
    def test_write_file_guardrails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mod = _load_codebase_server(root)

            # Blocks path traversal
            self.assertIn("error", mod.codebase_write_file("../escape.py", "x = 1"))
            # Blocks protected directories
            self.assertIn("error", mod.codebase_write_file(".git/config", "bad"))
            # Blocks disallowed extensions
            self.assertIn("error", mod.codebase_write_file("run.exe", "bad"))
            # Blocks oversized content
            self.assertIn("error", mod.codebase_write_file("big.py", "a" * 200))
            # Allows valid write inside root
            ok = mod.codebase_write_file("src/ok.py", "x = 42\n")
            self.assertEqual(ok.get("status"), "written")
            self.assertEqual((root / "src/ok.py").read_text(encoding="utf-8"), "x = 42\n")


class TestEdgesAndShellRunner(unittest.TestCase):
    def test_conditional_edges(self) -> None:
        self.assertEqual(route_after_approval({"approval_status": "pending"}), PAUSE_NODE)
        self.assertEqual(route_after_approval({"approval_status": "approved"}), "coder")
        self.assertEqual(route_after_approval({"approval_status": "rejected"}), "documenter")

        self.assertEqual(
            route_after_tests({"test_results": {"passed": True}, "attempt": 1, "max_attempts": 3}),
            "documenter",
        )
        self.assertEqual(
            route_after_tests({"test_results": {"passed": False}, "attempt": 1, "max_attempts": 3}),
            "coder",
        )
        self.assertEqual(
            route_after_tests({"test_results": {"passed": False}, "attempt": 3, "max_attempts": 3}),
            "documenter",
        )

    def test_shell_runner_pass_and_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok = run_tests([sys.executable, "-c", "print('ok')"], cwd=tmp)
            self.assertTrue(ok.passed)
            self.assertEqual(ok.returncode, 0)

            bad = run_tests([sys.executable, "-c", "raise SystemExit(2)"], cwd=tmp)
            self.assertFalse(bad.passed)
            self.assertEqual(bad.returncode, 2)


class TestWorkflowCheckpointsAndRetry(unittest.TestCase):
    def test_pause_reject_and_approve_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            target = repo / "app.py"
            target.write_text("VALUE = 1\n", encoding="utf-8")
            (repo / "test_app.py").write_text(
                "import unittest\nfrom app import VALUE\n"
                "class T(unittest.TestCase):\n"
                "    def test_v(self): self.assertEqual(VALUE, 2)\n",
                encoding="utf-8",
            )
            store = LocalCheckpointStore(repo / ".checkpoints")
            engine = WorkflowEngine(
                llm=LLMClient(backend="heuristic"),
                gather_context=False,
                use_mcp_for_writes=False,
                checkpoint_store=store,
            )

            paused = engine.start(
                "Change VALUE to 2",
                workspace_root=repo,
                test_command=[sys.executable, "-m", "unittest", "test_app.py"],
                approval_status="pending",
                proposed_edits=[{"path": "app.py", "summary": "Set VALUE=2", "content": "VALUE = 2\n"}],
                thread_id="t-reject",
            )
            self.assertEqual(paused["status"], "awaiting_approval")
            self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")

            rejected = engine.resume("t-reject", approval_status="rejected")
            self.assertEqual(rejected["status"], "rejected")
            self.assertEqual(rejected["files_changed"], [])
            self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")

            paused2 = engine.start(
                "Change VALUE to 2",
                workspace_root=repo,
                test_command=[sys.executable, "-m", "unittest", "test_app.py"],
                approval_status="pending",
                proposed_edits=[{"path": "app.py", "summary": "Set VALUE=2", "content": "VALUE = 2\n"}],
                thread_id="t-approve",
            )
            self.assertEqual(paused2["status"], "awaiting_approval")
            done = engine.resume("t-approve", approval_status="approved")
            self.assertEqual(done["status"], "completed")
            self.assertEqual(done["files_changed"], ["app.py"])
            self.assertTrue(done["test_results"]["passed"])

    def test_retry_loop_fail_then_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "num.py").write_text("N = 0\n", encoding="utf-8")
            (repo / "test_num.py").write_text(
                "import unittest\nfrom num import N\n"
                "class T(unittest.TestCase):\n"
                "    def test_n(self): self.assertEqual(N, 2)\n",
                encoding="utf-8",
            )

            def provider(state: WorkflowState):
                attempt = int(state.get("attempt", 0))
                val = 1 if attempt <= 1 else 2
                return [{"path": "num.py", "summary": f"Set N={val}", "content": f"N = {val}\n"}]

            engine = WorkflowEngine(
                llm=LLMClient(backend="heuristic"),
                edit_provider=provider,
                gather_context=False,
                use_mcp_for_writes=False,
                checkpoint_store=LocalCheckpointStore(repo / ".checkpoints"),
            )
            result = engine.start(
                "Set N to 2",
                workspace_root=repo,
                test_command=[sys.executable, "-m", "unittest", "test_num.py"],
                max_attempts=3,
                approval_status="approved",
                thread_id="t-retry",
            )
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["attempt"], 2)
            self.assertTrue(result["test_results"]["passed"])
            self.assertIn("PASSED", result["summary"])

    def test_capstone_demo_end_to_end_via_mcp(self) -> None:
        state = run_demo(auto_approve=True)
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["attempt"], 2)
        self.assertEqual(state["files_changed"], ["calculator.py"])
        self.assertTrue(state["test_results"]["passed"])


if __name__ == "__main__":
    unittest.main()
