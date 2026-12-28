# GitHub MCP Server

MCP server exposing GitHub REST API endpoints as standardized protocol tools. An
agent (or any MCP client) can call these tools to read issues, pull requests,
commits, and repository metadata without writing custom HTTP code against GitHub.

## Tools exposed

| Tool | Description |
|------|-------------|
| `github_list_issues` | List issues with optional state and label filters |
| `github_get_issue` | Fetch a single issue by number |
| `github_list_pull_requests` | List pull requests with optional state filter |
| `github_get_pull_request` | Fetch a single pull request by number |
| `github_list_commits` | List recent commits on a branch |
| `github_get_repo` | Get repository metadata |
| `github_create_issue` | Create a new issue (requires write permission on `GITHUB_TOKEN`) |
| `github_comment_issue` | Post a comment on an issue or PR (requires write permission on `GITHUB_TOKEN`) |

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env with your GitHub token, owner, and repo

# 3. Run the server
python server.py
```

The server starts a stdio-based MCP server on `localhost` by default, so you can
connect it from any MCP-compatible client (Cursor, Claude Desktop, VS Code with
MCP, or a custom FastMCP client).

### GitHub token

Create a classic fine-grained Personal Access Token with `read:repositories` and
`repo` scopes. Add it to `.env` as `GITHUB_TOKEN`. Unauthenticated requests are
subject to GitHub's stricter rate limits (60/hour).

## Example usage (Python client)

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

## Resume bullet

> Built a GitHub MCP server exposing six REST API endpoints (issues, PRs, commits,
> repo metadata) as Model Context Protocol tools, enabling agent-native access
> to GitHub data through a standardized protocol surface.
