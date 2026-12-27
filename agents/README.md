# Agent Framework (Phase 2)

Orchestration layer that sits on top of the Phase 1 MCP servers and handles:

1. **Tool discovery** (`mcp_client.py`) — Launches the configured stdio MCP servers from `config/mcp_servers.json`, runs the MCP JSON-RPC 2.0 handshake, and aggregates all discovered tools behind `MCPManager`.
2. **Planning** (`planner.py`) — Breaks a natural-language task into ordered `PlanStep` subtasks.
3. **Tool selection & chaining** (`tool_selector.py`) — Picks the exact MCP tool and arguments for each subtask, chaining context from earlier tool results.
4. **Execution & synthesis** (`executor.py`) — Runs the bounded plan-and-execute loop via `DevelopmentAgent`, records the trace, and produces a clear summary.
5. **Hybrid LLM adapter** (`llm_client.py`) — Works **100% offline** with the built-in heuristic planner/selector, and automatically upgrades to **Gemini** or **OpenAI** REST APIs whenever `GEMINI_API_KEY` or `OPENAI_API_KEY` is set in the root `.env`.

## Quick start

```powershell
# List all discovered tools across the 4 MCP servers
.\.venv\Scripts\python.exe run_agent.py --list-tools

# Run a multi-server task (offline heuristic mode by default)
.\.venv\Scripts\python.exe run_agent.py "Inspect codebase structure and search docs for MCP"

# Run with specific servers and JSON output
.\.venv\Scripts\python.exe run_agent.py "Check GitHub repo and recent commits" --servers github --json
```
