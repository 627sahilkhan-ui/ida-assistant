# Intelligent Development Assistant

An end-to-end AI development workflow built in three phases:

1. **Phase 1 — MCP Servers (Completed):** Four standalone stdio Model Context Protocol (MCP) servers exposing **17 tools** across GitHub, local codebase, documentation, and JIRA.
2. **Phase 2 — Agent Framework (Completed):** A hybrid plan-and-execute agent layer (`agents/`) with a stdio MCP JSON-RPC client, planner, tool selector with multi-step chaining, executor loop, and CLI runner (`run_agent.py`). Works **offline by default** and upgrades automatically when `GEMINI_API_KEY` or `OPENAI_API_KEY` is added to the root `.env`.
3. **Phase 3 — LangGraph Multi-Agent Workflow (Next):** Stateful `Planner -> Approval -> Coder <-> Tester -> Documenter` graph with conditional retry edges and human-in-the-loop checkpoints.

## Architecture

```text
User Task (CLI / run_agent.py)
   -> DevelopmentAgent (agents/executor.py)
      -> TaskPlanner (agents/planner.py)
      -> ToolSelector (agents/tool_selector.py)
      -> MCPManager / StdioMCPClient (agents/mcp_client.py)
         -> GitHub MCP   (6 tools)
         -> Codebase MCP (4 tools)
         -> Docs MCP     (3 tools)
         -> JIRA MCP     (4 tools)
      -> Synthesized Markdown / JSON Result
```

## MCP Servers (Phase 1)

| Server | Directory | Tools |
|--------|-----------|-------|
| GitHub MCP | `mcp_servers/github_server/` | `github_list_issues`, `github_get_issue`, `github_list_pull_requests`, `github_get_pull_request`, `github_list_commits`, `github_get_repo` |
| Codebase MCP | `mcp_servers/codebase_server/` | `codebase_list_files`, `codebase_read_file`, `codebase_search_files`, `codebase_get_tree` |
| Docs MCP | `mcp_servers/docs_server/` | `docs_list_pages`, `docs_read_page`, `docs_search_pages` |
| JIRA MCP | `mcp_servers/jira_server/` | `jira_list_issues`, `jira_get_issue`, `jira_search_issues`, `jira_get_project` |

## Agent Framework (Phase 2)

| Module | Responsibility |
|--------|----------------|
| `config/mcp_servers.json` | Declarative registry of the 4 MCP servers |
| `agents/models.py` | Shared dataclasses (`ToolSpec`, `PlanStep`, `ToolCall`, `ToolResult`, `AgentResult`) |
| `agents/mcp_client.py` | Stdio JSON-RPC 2.0 MCP client & multi-server `MCPManager` |
| `agents/llm_client.py` | Zero-SDK hybrid LLM adapter (`auto`, `heuristic`, `gemini`, `openai`) |
| `agents/planner.py` | Breaks natural-language tasks into ordered subtasks |
| `agents/tool_selector.py` | Picks MCP tools & arguments, chaining off prior tool results |
| `agents/executor.py` | ReAct-style plan-and-execute loop and grounded result synthesizer |
| `run_agent.py` | CLI entrypoint (`--list-tools`, `--servers`, `--backend`, `--json`) |

## Setup (Windows PowerShell)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure per-server .env files (copy and add GitHub / JIRA credentials)
Copy-Item mcp_servers\github_server\.env.example mcp_servers\github_server\.env
Copy-Item mcp_servers\codebase_server\.env.example mcp_servers\codebase_server\.env
Copy-Item mcp_servers\docs_server\.env.example mcp_servers\docs_server\.env
Copy-Item mcp_servers\jira_server\.env.example mcp_servers\jira_server\.env

# 4. (Optional) Enable Gemini or OpenAI for Phase 2 planning/synthesis
Copy-Item .env.example .env
```

## Usage Examples

```powershell
# Discover all 17 tools across the 4 MCP servers
python run_agent.py --list-tools

# Run a multi-server offline task (codebase + docs)
python run_agent.py "Inspect codebase structure, search codebase for \"load_dotenv\", and search docs for \"MCP\"" --servers codebase,docs

# Run with GitHub repo + recent commits as JSON
python run_agent.py "Inspect GitHub repo metadata and recent commits" --servers github --json

# Run syntax check and tests
python check_syntax.py
python -m unittest discover -s tests -v
```

## Prerequisites

- Python 3.10+
- `fastmcp>=2.0.0` — MCP server SDK ([FastMCP docs](https://gofastmcp.com/docs/getting-started/quickstart))
- `httpx>=0.27.0` — async HTTP client for GitHub, JIRA, Docs, and optional LLM APIs
- `python-dotenv>=1.0.0` — loads server and root `.env` files automatically

## What's Next

**Phase 3** will add `langgraph_workflow/` (`Planner -> Human Approval -> Coder <-> Tester -> Documenter` with shared state, conditional retry edges, and checkpoints), a capstone CLI entrypoint, and an end-to-end demo script.
