# Intelligent Development Assistant

An end-to-end AI development workflow built across three complete phases:

1. **Phase 1 — MCP Servers:** Four standalone stdio Model Context Protocol (MCP) servers exposing **22 tools** across GitHub (read + issue/comment write), local codebase (read + guarded `codebase_write_file`), documentation, and JIRA (read + issue/comment write).
2. **Phase 2 — Agent Framework (`agents/`):** Hybrid plan-and-execute agent layer with a stdio JSON-RPC 2.0 MCP client, planner, tool selector with context chaining, and grounded synthesizer. Works **offline by default** and auto-upgrades when `GEMINI_API_KEY` or `OPENAI_API_KEY` is added to root `.env`.
3. **Phase 3 — LangGraph Multi-Agent Workflow (`langgraph_workflow/`):** Stateful `Planner -> Human Approval -> Coder <-> Tester -> Documenter` workflow with checkpoint persistence, guarded MCP file edits, conditional retry edges, capstone CLI (`main.py`), and end-to-end demo (`demo.py`).

## System Architecture

```mermaid
flowchart TD
    U["User Task (main.py / demo.py)"] --> AG["Phase 2: DevelopmentAgent (agents/)"]
    subgraph L1["Phase 1: MCP Servers (22 Tools over stdio)"]
        GH["GitHub MCP (8 tools: read + write)"]
        CB["Codebase MCP (5 tools: read + guarded write)"]
        DS["Docs MCP (3 tools)"]
        JR["JIRA MCP (6 tools: read + write)"]
    end
    AG <-->|"JSON-RPC 2.0 over stdio"| L1
    U --> P["Planner Node"]
    subgraph L3["Phase 3: LangGraph Multi-Agent Workflow (langgraph_workflow/)"]
        P --> H["Human Approval Checkpoint"]
        H -->|"pending"| PAUSE["Save Checkpoint & Pause"]
        H -->|"rejected"| D["Documenter Node"]
        H -->|"approved"| C["Coder Node (Codebase MCP write)"]
        C --> T["Tester Node (tools/shell_runner.py)"]
        T -->|"tests fail & retries left"| C
        T -->|"tests pass or max attempts"| D
    end
    D --> OUT["Markdown Summary + Test Results"]
```

## Project Layout

| Path | Responsibility |
|------|----------------|
| `mcp_servers/github_server/` | GitHub REST API MCP server (8 tools incl. `github_create_issue`, `github_comment_issue`) |
| `mcp_servers/codebase_server/` | Local codebase MCP server with path-traversal guardrails (5 tools incl. `codebase_write_file`) |
| `mcp_servers/docs_server/` | Local markdown + fail-closed allowlisted URL MCP server (3 tools) |
| `mcp_servers/jira_server/` | Atlassian JIRA REST API v3 MCP server (6 tools incl. `jira_create_issue`, `jira_add_comment`) |
| `config/mcp_servers.json` | Declarative registry of the 4 MCP servers |
| `agents/` | Phase 2 stdio MCP client, hybrid LLM adapter, planner, tool selector, and executor |
| `tools/shell_runner.py` | Safe `shell=False` test runner with timeout and structured pass/fail output |
| `langgraph_workflow/` | Phase 3 `WorkflowState`, nodes, conditional edges, `StateGraph` assembly, and JSON checkpoint store |
| `main.py` | Single capstone CLI covering Phases 1–3 (`--list-tools`, read-only agent, `--workflow`, `--resume`) |
| `run_agent.py` | Phase 2 agent CLI entrypoint |
| `demo.py` | Self-contained end-to-end demo (temp repo, approval pause, fail → retry → pass loop) |
| `tests/` | Unit tests, live stdio integration tests, and Phase 3 workflow/guardrail tests |

## Setup (Windows PowerShell)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure per-server .env files (copy and fill GitHub / JIRA credentials)
Copy-Item mcp_servers\github_server\.env.example mcp_servers\github_server\.env
Copy-Item mcp_servers\codebase_server\.env.example mcp_servers\codebase_server\.env
Copy-Item mcp_servers\docs_server\.env.example mcp_servers\docs_server\.env
Copy-Item mcp_servers\jira_server\.env.example mcp_servers\jira_server\.env

# 4. (Optional) Enable Gemini or OpenAI for planning/synthesis
Copy-Item .env.example .env
```

> **Windows note:** If Windows Application Control blocks native Rust DLLs (`rpds-py` in `fastmcp.Client` or `_uuid_utils.pyd` in `langgraph`), `agents/mcp_client.py` talks standard MCP JSON-RPC 2.0 over stdio and `langgraph_workflow/graph.py` transparently falls back to its built-in pure-Python engine executing the **exact same nodes, conditional edges, and checkpoints**. On Linux/macOS or environments without that restriction, it executes via `langgraph.graph.StateGraph`.

## Usage Examples

```powershell
# 1. Run the end-to-end Phase 3 capstone demo
python demo.py --auto-approve
# (or omit --auto-approve to inspect the diff and approve interactively!)

# 2. List all 22 discovered MCP tools
python main.py --list-tools

# 3. Run Phase 2 read-only agent across GitHub / Codebase / Docs
python main.py "Inspect my GitHub repo metadata and recent commits" --servers github
python main.py "Inspect codebase structure and search docs for MCP" --servers codebase,docs

# 4. Run Phase 3 workflow with human approval checkpoint
python main.py --workflow "Fix bug in app.py" --workspace path\to\repo --test-cmd "python -m unittest"
python main.py --resume <thread_id> --decision approved

# 5. Run syntax checks and full test suite
python check_syntax.py
python -m unittest discover -s tests -v
```

## Resume Highlights

- Built **four standalone MCP servers** exposing **22 standardized tools** across GitHub (issues, PRs, commits, repo metadata, issue creation & comments), local codebase (with guarded read/write path-traversal protection), docs (fail-closed URL allowlist), and JIRA REST API v3 (issues, JQL search, project metadata, ADF issue creation & comments).
- Engineered a **hybrid Agent Framework** with a custom stdio JSON-RPC 2.0 MCP client, multi-step context chaining, and zero-SDK Gemini/OpenAI/offline heuristic backends.
- Orchestrated a **stateful LangGraph multi-agent workflow** (`Planner -> Human Approval -> Coder <-> Tester -> Documenter`) featuring diff previews, pause/resume checkpoints, and automated test-failure retry loops.
