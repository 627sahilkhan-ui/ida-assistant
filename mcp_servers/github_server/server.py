"""GitHub MCP Server

Exposes GitHub REST API endpoints as Model Context Protocol tools so that an
agent can read issues, pull requests, commits, and repository metadata through
a single standardized protocol surface.

Tools:
- github_list_issues - List issues for the configured repository.
- github_get_issue - Fetch a single issue by number.
- github_list_pull_requests - List pull requests for the repository.
- github_get_pull_request - Fetch a single pull request by number.
- github_list_commits - List recent commits on a branch.
- github_get_repo - Get repository metadata.
- github_create_issue - Create a new issue in the repository.
- github_comment_issue - Add a comment to an existing issue or pull request.

Environment variables:
- GITHUB_TOKEN - Personal access token for authenticated requests (optional but recommended).
- GITHUB_OWNER - Repository owner (organization or user).
- GITHUB_REPO - Repository name.
- GITHUB_BASE_URL - GitHub API base URL (defaults to https://api.github.com).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, List, Optional

import httpx
from dotenv import load_dotenv
from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv(Path(__file__).resolve().parent / ".env")

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_OWNER = os.getenv("GITHUB_OWNER", "owner")
GITHUB_REPO = os.getenv("GITHUB_REPO", "repo")
GITHUB_BASE_URL = os.getenv("GITHUB_BASE_URL", "https://api.github.com").rstrip("/")

HEADERS: dict[str, str] = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}
if GITHUB_TOKEN:
    HEADERS["Authorization"] = f"Bearer {GITHUB_TOKEN}"

# ---------------------------------------------------------------------------
# FastMCP application
# ---------------------------------------------------------------------------

mcp = FastMCP(name="github-mcp-server")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _request(
    method: str,
    path: str,
    params: dict | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any] | list[Any]:
    """Make a request to the GitHub REST API and return parsed JSON."""
    url = f"{GITHUB_BASE_URL}{path}"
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


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------


@mcp.tool
async def github_list_issues(
    state: str = "open",
    labels: Optional[str] = None,
    per_page: int = 10,
) -> List[dict[str, Any]]:
    """List issues for the configured repository.

    Args:
        state: Issue state filter - "open", "closed", or "all".
        labels: Comma-separated label names to filter by (optional).
        per_page: Maximum number of issues to return (default 10).
    """
    params: dict[str, Any] = {
        "state": state,
        "per_page": max(1, min(per_page, 100)),
    }
    if labels:
        params["labels"] = labels

    data = await _request("GET", f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}/issues", params)
    if isinstance(data, dict) and data.get("error"):
        return [{"error": data.get("message", "Unknown error")}]
    if not isinstance(data, list):
        return [{"error": "Unexpected response format from GitHub API"}]

    return [
        {
            "number": item.get("number"),
            "title": item.get("title"),
            "state": item.get("state"),
            "labels": [label.get("name") for label in item.get("labels", [])],
            "url": item.get("html_url"),
            "created_at": item.get("created_at"),
            "author": (item.get("user") or {}).get("login"),
        }
        for item in data
        if "pull_request" not in item
    ]


@mcp.tool
async def github_get_issue(number: int) -> dict[str, Any]:
    """Fetch a single GitHub issue by its number.

    Args:
        number: The issue number.
    """
    data = await _request(
        "GET", f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}/issues/{number}"
    )
    if not isinstance(data, dict):
        return {"error": "Unexpected response format from GitHub API"}
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    return {
        "number": data.get("number"),
        "title": data.get("title"),
        "body": data.get("body"),
        "state": data.get("state"),
        "labels": [label.get("name") for label in data.get("labels", [])],
        "url": data.get("html_url"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "author": (data.get("user") or {}).get("login"),
        "comments": data.get("comments"),
    }


@mcp.tool
async def github_list_pull_requests(
    state: str = "open",
    per_page: int = 10,
) -> List[dict[str, Any]]:
    """List pull requests for the configured repository.

    Args:
        state: PR state filter - "open", "closed", or "all".
        per_page: Maximum number of PRs to return (default 10).
    """
    params: dict[str, Any] = {
        "state": state,
        "per_page": max(1, min(per_page, 100)),
    }

    data = await _request(
        "GET", f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}/pulls", params
    )
    if isinstance(data, dict) and data.get("error"):
        return [{"error": data.get("message", "Unknown error")}]
    if not isinstance(data, list):
        return [{"error": "Unexpected response format from GitHub API"}]

    return [
        {
            "number": item.get("number"),
            "title": item.get("title"),
            "state": item.get("state"),
            "head": (item.get("head") or {}).get("ref"),
            "base": (item.get("base") or {}).get("ref"),
            "url": item.get("html_url"),
            "created_at": item.get("created_at"),
            "author": (item.get("user") or {}).get("login"),
        }
        for item in data
    ]


@mcp.tool
async def github_get_pull_request(number: int) -> dict[str, Any]:
    """Fetch a single pull request by its number.

    Args:
        number: The pull request number.
    """
    data = await _request(
        "GET", f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}/pulls/{number}"
    )
    if not isinstance(data, dict):
        return {"error": "Unexpected response format from GitHub API"}
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    return {
        "number": data.get("number"),
        "title": data.get("title"),
        "body": data.get("body"),
        "state": data.get("state"),
        "head": (data.get("head") or {}).get("ref"),
        "base": (data.get("base") or {}).get("ref"),
        "url": data.get("html_url"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "author": (data.get("user") or {}).get("login"),
    }


@mcp.tool
async def github_list_commits(
    branch: Optional[str] = None,
    per_page: int = 10,
) -> List[dict[str, Any]]:
    """List recent commits on a branch.

    Args:
        branch: Branch name (defaults to the repository default branch).
        per_page: Maximum number of commits to return (default 10).
    """
    params: dict[str, Any] = {
        "per_page": max(1, min(per_page, 100)),
    }
    if branch:
        params["sha"] = branch

    data = await _request(
        "GET", f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}/commits", params
    )
    if isinstance(data, dict) and data.get("error"):
        return [{"error": data.get("message", "Unknown error")}]
    if not isinstance(data, list):
        return [{"error": "Unexpected response format from GitHub API"}]

    results: List[dict[str, Any]] = []
    for item in data:
        commit = item.get("commit") or {}
        raw_message = commit.get("message") or ""
        first_line = raw_message.splitlines()[0] if raw_message else ""
        author = commit.get("author") or {}
        results.append(
            {
                "sha": item.get("sha"),
                "message": first_line,
                "author": author.get("name"),
                "date": author.get("date"),
                "url": item.get("html_url"),
            }
        )
    return results


@mcp.tool
async def github_get_repo() -> dict[str, Any]:
    """Get metadata for the configured repository."""
    data = await _request("GET", f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}")
    if not isinstance(data, dict):
        return {"error": "Unexpected response format from GitHub API"}
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    return {
        "name": data.get("name"),
        "full_name": data.get("full_name"),
        "description": data.get("description"),
        "default_branch": data.get("default_branch"),
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "open_issues": data.get("open_issues_count"),
        "url": data.get("html_url"),
    }


@mcp.tool
async def github_create_issue(
    title: str,
    body: str = "",
    labels: Optional[List[str]] = None,
) -> dict[str, Any]:
    """Create a new issue in the configured GitHub repository.

    Args:
        title: Short title for the new issue.
        body: Optional markdown body describing the issue.
        labels: Optional list of label names to attach.
    """
    clean_title = title.strip()
    if not clean_title:
        return {"error": "Issue title must not be empty"}
    if not GITHUB_TOKEN:
        return {"error": "GITHUB_TOKEN is required to create issues"}

    payload: dict[str, Any] = {"title": clean_title, "body": body}
    if labels:
        payload["labels"] = [lbl.strip() for lbl in labels if lbl.strip()]

    data = await _request(
        "POST",
        f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}/issues",
        json_body=payload,
    )
    if not isinstance(data, dict):
        return {"error": "Unexpected response format from GitHub API"}
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    return {
        "number": data.get("number"),
        "title": data.get("title"),
        "state": data.get("state"),
        "labels": [label.get("name") for label in data.get("labels", [])],
        "url": data.get("html_url"),
        "created_at": data.get("created_at"),
        "author": (data.get("user") or {}).get("login"),
    }


@mcp.tool
async def github_comment_issue(number: int, body: str) -> dict[str, Any]:
    """Post a comment on an existing GitHub issue or pull request.

    Args:
        number: The issue or pull request number.
        body: Markdown text of the comment.
    """
    clean_body = body.strip()
    if number < 1:
        return {"error": "Issue number must be >= 1"}
    if not clean_body:
        return {"error": "Comment body must not be empty"}
    if not GITHUB_TOKEN:
        return {"error": "GITHUB_TOKEN is required to post comments"}

    data = await _request(
        "POST",
        f"/repos/{GITHUB_OWNER}/{GITHUB_REPO}/issues/{number}/comments",
        json_body={"body": clean_body},
    )
    if not isinstance(data, dict):
        return {"error": "Unexpected response format from GitHub API"}
    if data.get("error"):
        return {"error": data.get("message", "Unknown error")}

    return {
        "id": data.get("id"),
        "issue_number": number,
        "body": data.get("body"),
        "url": data.get("html_url"),
        "created_at": data.get("created_at"),
        "author": (data.get("user") or {}).get("login"),
    }


if __name__ == "__main__":
    mcp.run()
