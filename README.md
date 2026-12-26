# Intelligent Development Assistant — Phase 1: MCP Servers

Phase 1 delivers four Model Context Protocol (MCP) servers that expose external
tools (GitHub, JIRA, documentation, local codebase) to an agent through a
single standardized protocol surface. These servers are the integration layer
for the full Intelligent Development Assistant (see project plan).

## Servers

| Server | Directory | What it exposes |
|--------|-----------|-----------------|
| GitHub MCP | `mcp_servers/github_server/` | Issues, pull requests, commits, repo metadata via GitHub REST API |
| Codebase MCP | `mcp_servers/codebase_server/` | Local file listing, read, text search, directory tree |
| Docs MCP | `mcp_servers/docs_server/` | Documentation pages from a local folder or allowed URLs |
| JIRA MCP | `mcp_servers/jira_server/` | Issues, search (JQL), project metadata via Atlassian REST API |

Each server is standalone: it has its own `server.py`, `requirements.txt`, and
`README.md`, and runs independently as an MCP stdio server.

## Setup (per server)

```bash
cd mcp_servers/github_server        # or codebase_server, docs_server, jira_server
pip install -r requirements.txt
cp .env.example .env                # PowerShell: Copy-Item .env.example .env
python server.py
```

## Prerequisites

- Python 3.10+
- `fastmcp>=2.0.0` — MCP server SDK ([FastMCP docs](https://gofastmcp.com/docs/getting-started/quickstart))
- `httpx>=0.27.0` — HTTP client for GitHub/JIRA/Docs servers
- `python-dotenv>=1.0.0` — loads each server's `.env` file when run directly

## Example usage (any MCP client)

```python
from fastmcp import Client

async def main():
    async with Client("mcp_servers/github_server/server.py") as client:
        issues = await client.call_tool("github_list_issues", {
            "state": "open",
            "per_page": 5,
        })
        print(issues)
```

## Resume bullets

- Built four Model Context Protocol (MCP) servers exposing GitHub, JIRA,
  local codebase, and documentation tools to AI agents through a standardized
  protocol surface
- Implemented GitHub MCP server with six REST API endpoints (issues, PRs,
  commits, repo metadata) enabling agent-native access to repository data
- Designed Codebase MCP server with file listing, read, grep-style search, and
  directory tree tools with path-traversal guardrails
- Configured environment-driven authentication (GitHub PAT, Atlassian API
  token) and configurable roots/limits per server

## What's next

Phase 2 adds an agent framework layer that decides which MCP tools to call for
a user task, and Phase 3 wires everything into a LangGraph multi-agent
workflow (Planner → Coder → Tester → Documenter).
