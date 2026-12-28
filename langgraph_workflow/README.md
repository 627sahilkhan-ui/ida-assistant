# LangGraph Multi-Agent Workflow (Phase 3)

Stateful multi-agent orchestration connecting Phase 1 MCP servers and Phase 2 agents:

```text
START -> planner -> approval --(pending)---> [PAUSE & CHECKPOINT]
                        |
                        +--(rejected)---> documenter -> END
                        |
                        +--(approved)---> coder -> tester --(pass / max attempts)--> documenter -> END
                                            ^         |
                                            +-(fail)--+
```

## Modules

| File | Responsibility |
|------|----------------|
| `state.py` | `WorkflowState` TypedDict (`task`, `plan`, `context`, `proposed_edits`, `files_changed`, `test_results`, `approval_status`, `attempt`, `summary`, `messages`) |
| `nodes.py` | `planner`, `approval`, `coder` (edits via Codebase MCP `codebase_write_file`), `tester` (via `tools/shell_runner.py`), and `documenter` |
| `edges.py` | Conditional routers: `route_after_approval` and `route_after_tests` |
| `graph.py` | Genuine `langgraph.graph.StateGraph` assembly + `LocalCheckpointStore` + automatic pure-Python fallback when Windows Application Control blocks LangGraph's native DLLs |
