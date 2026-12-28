"""JIRA MCP Server

Exposes Atlassian JIRA REST API endpoints as Model Context Protocol tools so an
agent can read tickets, search issues, and fetch issue details through a
standardized protocol surface.

Tools:
- jira_list_issues - List issues for a JIRA project with optional JQL filter.
- jira_get_issue - Fetch a single issue by key.
- jira_search_issues - Search issues using a JQL query.
- jira_get_project - Get project metadata.
- jira_create_issue - Create a new JIRA issue in a project.
- jira_add_comment - Add a comment to an existing JIRA issue.

Environment variables:
- JIRA_BASE_URL - Your Atlassian site URL (e.g. https://your-domain.atlassian.net).
- JIRA_EMAIL - Atlassian account email (used for Basic auth).
- JIRA_API_TOKEN - Atlassian API token (used for Basic auth).
- JIRA_PROJECT - Default project key (optional, used as search scope).
"""

from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any, List, Optional
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv(Path(__file__).resolve().parent / ".env")

JIRA_BASE_URL = os.getenv("JIRA_BASE_URL", "").rstrip("/")
JIRA_EMAIL = os.getenv("JIRA_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")
JIRA_PROJECT = os.getenv("JIRA_PROJECT", "")

HEADERS: dict[str, str] = {
    "Accept": "application/json",
    "Content-Type": "application/json",
}
if JIRA_EMAIL and JIRA_API_TOKEN:
    credentials = f"{JIRA_EMAIL}:{JIRA_API_TOKEN}"
    encoded = base64.b64encode(credentials.encode()).decode()
    HEADERS["Authorization"] = f"Basic {encoded}"


def _auth_configured() -> bool:
    return bool(JIRA_BASE_URL and JIRA_EMAIL and JIRA_API_TOKEN)


# ---------------------------------------------------------------------------
# FastMCP application
# ---------------------------------------------------------------------------

mcp = FastMCP(name="jira-mcp-server")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _request(
    method: str,
    path: str,
    params: dict | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Make a request to the JIRA REST API and return parsed JSON."""
    if not _auth_configured():
        return {
            "error": True,
            "status": None,
            "message": "JIRA authentication not configured",
        }

    url = f"{JIRA_BASE_URL}{path}"
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(
                method, url, headers=HEADERS, params=params, json=json_body
            )
            if response.status_code >= 400:
                return {
                    "error": True,
                    "status": response.status_code,
                    "message": response.text[:500],
                }
            return response.json()
    except (httpx.RequestError, ValueError) as exc:
        return {"error": True, "status": None, "message": str(exc)}


def _to_adf(text: str) -> dict[str, Any]:
    """Convert plain text into minimal Atlassian Document Format (ADF) for JIRA v3."""
    paragraphs = [
        {
            "type": "paragraph",
            "content": [{"type": "text", "text": line}],
        }
        for line in text.splitlines()
        if line.strip()
    ]
    if not paragraphs:
        paragraphs = [{"type": "paragraph", "content": []}]
    return {"type": "doc", "version": 1, "content": paragraphs}


def _format_issue_summary(item: dict[str, Any]) -> dict[str, Any]:
    fields = item.get("fields") or {}
    return {
        "key": item.get("key"),
        "summary": fields.get("summary"),
        "status": (fields.get("status") or {}).get("name"),
        "issuetype": (fields.get("issuetype") or {}).get("name"),
        "priority": (fields.get("priority") or {}).get("name"),
        "assignee": (fields.get("assignee") or {}).get("displayName"),
        "reporter": (fields.get("reporter") or {}).get("displayName"),
        "created": fields.get("created"),
        "updated": fields.get("updated"),
        "url": f"{JIRA_BASE_URL}/browse/{item.get('key')}",
    }


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------


@mcp.tool
async def jira_list_issues(
    project: Optional[str] = None,
    jql: Optional[str] = None,
    max_results: int = 10,
) -> List[dict[str, Any]]:
    """List issues for a JIRA project.

    Args:
        project: Project key (defaults to JIRA_PROJECT env var).
        jql: Optional JQL query to filter results.
        max_results: Maximum number of issues to return (default 10).
    """
    project_key = project or JIRA_PROJECT
    if jql:
        final_jql = jql
    elif project_key:
        final_jql = f"project = {project_key} ORDER BY updated DESC"
    else:
        return [{"error": "No project specified and JIRA_PROJECT not set"}]

    params: dict[str, Any] = {
        "jql": final_jql,
        "maxResults": max(1, min(max_results, 100)),
        "fields": "summary,status,assignee,reporter,created,updated,priority,issuetype",
    }

    data = await _request("GET", "/rest/api/3/search/jql", params)
    if data.get("error"):
        return [{"error": data.get("message", "Unknown error")}]

    return [_format_issue_summary(item) for item in data.get("issues", [])]


@mcp.tool
async def jira_get_issue(issue_key: str) -> dict[str, Any]:
    """Fetch a single JIRA issue by its key (e.g. PROJ-123).

    Args:
        issue_key: The issue key.
    """
    safe_key = quote(issue_key, safe="")
    data = await _request(
        "GET",
        f"/rest/api/3/issue/{safe_key}",
        params={"fields": "*all"},
    )
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    fields = data.get("fields") or {}
    return {
        "key": data.get("key"),
        "summary": fields.get("summary"),
        "description": fields.get("description"),
        "status": (fields.get("status") or {}).get("name"),
        "issuetype": (fields.get("issuetype") or {}).get("name"),
        "priority": (fields.get("priority") or {}).get("name"),
        "assignee": (fields.get("assignee") or {}).get("displayName"),
        "reporter": (fields.get("reporter") or {}).get("displayName"),
        "created": fields.get("created"),
        "updated": fields.get("updated"),
        "url": f"{JIRA_BASE_URL}/browse/{safe_key}",
    }


@mcp.tool
async def jira_search_issues(
    jql: str,
    max_results: int = 10,
) -> List[dict[str, Any]]:
    """Search JIRA issues using a JQL query.

    Args:
        jql: JQL query string.
        max_results: Maximum number of issues to return (default 10).
    """
    params: dict[str, Any] = {
        "jql": jql,
        "maxResults": max(1, min(max_results, 100)),
        "fields": "summary,status,assignee,reporter,created,updated,priority,issuetype",
    }

    data = await _request("GET", "/rest/api/3/search/jql", params)
    if data.get("error"):
        return [{"error": data.get("message", "Unknown error")}]

    return [_format_issue_summary(item) for item in data.get("issues", [])]


@mcp.tool
async def jira_get_project(project_key: Optional[str] = None) -> dict[str, Any]:
    """Get metadata for a JIRA project.

    Args:
        project_key: The project key (defaults to JIRA_PROJECT env var).
    """
    key = project_key or JIRA_PROJECT
    if not key:
        return {"error": "No project specified and JIRA_PROJECT not set"}
    safe_project_key = quote(key, safe="")
    data = await _request("GET", f"/rest/api/3/project/{safe_project_key}")
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    return {
        "key": data.get("key"),
        "name": data.get("name"),
        "project_type": data.get("projectTypeKey"),
        "lead": (data.get("lead") or {}).get("displayName"),
        "url": f"{JIRA_BASE_URL}/browse/{data.get('key')}",
    }


@mcp.tool
async def jira_create_issue(
    summary: str,
    description: str = "",
    project_key: Optional[str] = None,
    issuetype: str = "Task",
) -> dict[str, Any]:
    """Create a new issue in a JIRA project.

    Args:
        summary: Short title/summary for the issue.
        description: Plain-text description (converted to Atlassian Document Format).
        project_key: Target project key (defaults to JIRA_PROJECT env var).
        issuetype: Issue type name (default "Task", e.g. "Bug", "Story").
    """
    clean_summary = summary.strip()
    target_project = (project_key or JIRA_PROJECT).strip()
    if not target_project:
        return {"error": "No project specified and JIRA_PROJECT not set"}
    if not clean_summary:
        return {"error": "Issue summary must not be empty"}

    payload: dict[str, Any] = {
        "fields": {
            "project": {"key": target_project},
            "summary": clean_summary,
            "description": _to_adf(description),
            "issuetype": {"name": issuetype.strip() or "Task"},
        }
    }
    data = await _request("POST", "/rest/api/3/issue", json_body=payload)
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    issue_key = data.get("key")
    return {
        "id": data.get("id"),
        "key": issue_key,
        "summary": clean_summary,
        "issuetype": issuetype.strip() or "Task",
        "project": target_project,
        "url": f"{JIRA_BASE_URL}/browse/{issue_key}" if issue_key else None,
    }


@mcp.tool
async def jira_add_comment(issue_key: str, body: str) -> dict[str, Any]:
    """Add a comment to an existing JIRA issue.

    Args:
        issue_key: The issue key (e.g. KAN-1).
        body: Plain-text comment body (converted to Atlassian Document Format).
    """
    clean_key = issue_key.strip()
    clean_body = body.strip()
    if not clean_key:
        return {"error": "Issue key must not be empty"}
    if not clean_body:
        return {"error": "Comment body must not be empty"}

    safe_key = quote(clean_key, safe="")
    data = await _request(
        "POST",
        f"/rest/api/3/issue/{safe_key}/comment",
        json_body={"body": _to_adf(clean_body)},
    )
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    return {
        "id": data.get("id"),
        "issue_key": clean_key,
        "created": data.get("created"),
        "url": f"{JIRA_BASE_URL}/browse/{safe_key}",
    }


if __name__ == "__main__":
    mcp.run()
