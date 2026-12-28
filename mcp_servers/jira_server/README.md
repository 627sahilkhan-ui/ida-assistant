# JIRA MCP Server

MCP server exposing Atlassian JIRA REST API endpoints as standardized protocol tools so an
agent can read tickets, search issues, and fetch issue details through a
single standardized protocol surface.

## Tools exposed

| Tool | Description |
|------|-------------|
| `jira_list_issues` | List issues for a JIRA project with optional JQL filter |
| `jira_get_issue` | Fetch a single issue by key |
| `jira_search_issues` | Search issues using a JQL query |
| `jira_get_project` | Get project metadata (defaults to `JIRA_PROJECT`) |
| `jira_create_issue` | Create a new issue in a project (plain text auto-converted to ADF) |
| `jira_add_comment` | Add a comment to an existing issue (plain text auto-converted to ADF) |

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env with your Atlassian site URL, email, and API token

# 3. Run the server
python server.py
```

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `JIRA_BASE_URL` | Yes | Your Atlassian site URL (e.g. https://your-domain.atlassian.net) |
| `JIRA_EMAIL` | Yes | Atlassian account email (used for Basic auth) |
| `JIRA_API_TOKEN` | Yes | Atlassian API token (used for Basic auth) |
| `JIRA_PROJECT` | No | Default project key (used as search scope) |

## Getting an API token

Create an API token at https://id.atlassian.com/manage-profile/security/api-tokens and add it to `.env` as `JIRA_API_TOKEN`.

## Resume bullet

> Built a JIRA MCP server exposing issue listing, retrieval, JQL search, and project metadata through the Model Context Protocol, enabling agent-native access to Atlassian project data via REST API.
