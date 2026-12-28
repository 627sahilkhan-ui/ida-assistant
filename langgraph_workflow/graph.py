"""LangGraph graph assembly, checkpoint persistence, and resilient runner.

Assembles a real `langgraph.graph.StateGraph(WorkflowState)` whenever LangGraph
imports cleanly. On Windows systems where Application Control blocks LangGraph's
unsigned native DLLs (`_uuid_utils.pyd`), it runs the exact same node functions,
conditional edges, and JSON checkpoint snapshots via a lightweight pure-Python
state-graph runner so the entire workflow works seamlessly everywhere.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from agents.llm_client import LLMClient
from langgraph_workflow.edges import PAUSE_NODE, route_after_approval, route_after_tests
from langgraph_workflow.nodes import EditProvider, build_nodes
from langgraph_workflow.state import WorkflowState, initial_state

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CHECKPOINT_DIR = PROJECT_ROOT / ".checkpoints"


class LocalCheckpointStore:
    """Simple JSON checkpoint store supporting pause/resume across CLI runs."""

    def __init__(self, checkpoint_dir: Path | None = None) -> None:
        self.checkpoint_dir = checkpoint_dir or DEFAULT_CHECKPOINT_DIR

    def _path_for(self, thread_id: str) -> Path:
        safe = "".join(c for c in thread_id if c.isalnum() or c in "-_") or "default"
        return self.checkpoint_dir / f"{safe}.json"

    def save(self, thread_id: str, state: WorkflowState) -> Path:
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        path = self._path_for(thread_id)
        path.write_text(json.dumps(dict(state), indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def load(self, thread_id: str) -> WorkflowState | None:
        path = self._path_for(thread_id)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return WorkflowState(**data)

    def clear(self, thread_id: str) -> None:
        path = self._path_for(thread_id)
        if path.is_file():
            path.unlink()


def try_build_langgraph_app(nodes: dict[str, Any], checkpointer: Any = None):
    """Build and compile a genuine LangGraph StateGraph if importable."""
    try:
        from langgraph.checkpoint.memory import MemorySaver
        from langgraph.graph import END, START, StateGraph
    except (ImportError, OSError):
        return None

    graph = StateGraph(WorkflowState)
    graph.add_node("planner", nodes["planner"])
    graph.add_node("approval", nodes["approval"])
    graph.add_node("coder", nodes["coder"])
    graph.add_node("tester", nodes["tester"])
    graph.add_node("documenter", nodes["documenter"])

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "approval")
    graph.add_conditional_edges(
        "approval",
        route_after_approval,
        {
            "coder": "coder",
            "documenter": "documenter",
            PAUSE_NODE: END,
        },
    )
    graph.add_edge("coder", "tester")
    graph.add_conditional_edges(
        "tester",
        route_after_tests,
        {
            "coder": "coder",
            "documenter": "documenter",
        },
    )
    graph.add_edge("documenter", END)

    saver = checkpointer if checkpointer is not None else MemorySaver()
    return graph.compile(checkpointer=saver)


class WorkflowEngine:
    """Unified runner for Planner -> Approval -> Coder <-> Tester -> Documenter."""

    def __init__(
        self,
        *,
        llm: LLMClient | None = None,
        edit_provider: EditProvider | None = None,
        gather_context: bool = True,
        use_mcp_for_writes: bool = True,
        checkpoint_store: LocalCheckpointStore | None = None,
    ) -> None:
        self.llm = llm or LLMClient()
        self.nodes = build_nodes(
            llm=self.llm,
            edit_provider=edit_provider,
            gather_context=gather_context,
            use_mcp_for_writes=use_mcp_for_writes,
        )
        self.checkpoints = checkpoint_store or LocalCheckpointStore()
        self._langgraph_app = try_build_langgraph_app(self.nodes)
        self.engine_name = "langgraph" if self._langgraph_app is not None else "local-state-graph"

    def start(
        self,
        task: str,
        *,
        workspace_root: str | Path = ".",
        test_command: list[str] | None = None,
        max_attempts: int = 3,
        approval_status: str = "pending",
        proposed_edits: list[dict[str, str]] | None = None,
        thread_id: str | None = None,
    ) -> WorkflowState:
        """Start a new workflow run (pauses at approval if status is 'pending')."""
        tid = thread_id or uuid.uuid4().hex[:8]
        state = initial_state(
            task,
            thread_id=tid,
            workspace_root=str(Path(workspace_root).resolve()),
            test_command=test_command,
            max_attempts=max_attempts,
            approval_status=approval_status,
            proposed_edits=proposed_edits,
        )
        state["engine"] = self.engine_name

        if self._langgraph_app is not None:
            result = self._langgraph_app.invoke(
                state,
                config={"configurable": {"thread_id": tid}},
            )
            final_state = WorkflowState(**result)
        else:
            final_state = self._run_local_from(state, start_node="planner")

        self.checkpoints.save(tid, final_state)
        return final_state

    def resume(self, thread_id: str, *, approval_status: str) -> WorkflowState:
        """Resume a paused workflow checkpoint with 'approved' or 'rejected'."""
        saved = self.checkpoints.load(thread_id)
        if saved is None:
            raise FileNotFoundError(f"No workflow checkpoint found for thread '{thread_id}'")

        saved["approval_status"] = approval_status
        saved["engine"] = self.engine_name
        final_state = self._run_local_from(saved, start_node="approval")
        self.checkpoints.save(thread_id, final_state)
        return final_state

    def _run_local_from(self, state: WorkflowState, *, start_node: str) -> WorkflowState:
        current: str | None = start_node
        while current is not None:
            state = WorkflowState(**self.nodes[current](state))
            if current == "planner":
                current = "approval"
            elif current == "approval":
                next_node = route_after_approval(state)
                current = None if next_node == PAUSE_NODE else next_node
            elif current == "coder":
                current = "tester"
            elif current == "tester":
                current = route_after_tests(state)
            elif current == "documenter":
                current = None
        return state
