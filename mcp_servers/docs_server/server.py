"""Docs MCP Server

Fetches documentation pages from a local folder (markdown/text files) or from
configured public URLs, exposing them as Model Context Protocol tools so an
agent can read documentation without leaving its tool surface.

Tools:
- docs_list_pages - List available documentation pages from the local docs root.
- docs_read_page - Read a single documentation page by name or URL.
- docs_search_pages - Search page contents for a query string.

Environment variables:
- DOCS_ROOT - Local folder containing documentation files (default: ./docs).
- DOCS_ALLOWED_URLS - Comma-separated list of allowed public URLs to fetch.
- DOCS_MAX_PAGE_SIZE - Maximum bytes to read from a single page (default 200_000).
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

DOCS_ROOT = Path(os.getenv("DOCS_ROOT", "docs")).expanduser().resolve()
_MAX_PAGE_SIZE = int(os.getenv("DOCS_MAX_PAGE_SIZE", "200000"))
_allowed_urls_env = os.getenv("DOCS_ALLOWED_URLS", "")
ALLOWED_URLS = (
    {u.strip() for u in _allowed_urls_env.split(",") if u.strip()}
    if _allowed_urls_env
    else set()
)


def _is_within_root(path: Path) -> bool:
    try:
        path.relative_to(DOCS_ROOT)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# FastMCP application
# ---------------------------------------------------------------------------

mcp = FastMCP(name="docs-mcp-server")


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------


@mcp.tool
def docs_list_pages(extension: Optional[str] = ".md") -> List[dict[str, Any]]:
    """List documentation pages from the local docs root.

    Args:
        extension: File extension filter (default ".md"). Use None for all files.
    """
    ext_filter = extension.lower() if extension else None
    results: List[dict[str, Any]] = []
    if DOCS_ROOT.is_dir():
        for entry in sorted(DOCS_ROOT.rglob("*")):
            if not entry.is_file():
                continue
            if ext_filter and not entry.name.lower().endswith(ext_filter):
                continue
            results.append({
                "name": entry.name,
                "path": str(entry.relative_to(DOCS_ROOT)),
                "size": entry.stat().st_size,
            })
    return results


@mcp.tool
def docs_read_page(page_path: str) -> dict[str, Any]:
    """Read a single documentation page.

    Args:
        page_path: Relative path from DOCS_ROOT (e.g. "getting-started.md") or
            an allowed absolute URL if configured.
    """
    # URL fetch path (fail closed when allowlist is empty)
    if page_path.startswith(("http://", "https://")):
        if not ALLOWED_URLS:
            return {
                "error": "URL fetching is disabled (DOCS_ALLOWED_URLS is not configured)"
            }
        if page_path not in ALLOWED_URLS:
            return {"error": "URL not in allowed list"}
        return _fetch_url(page_path)

    target = (DOCS_ROOT / page_path).resolve()
    if not _is_within_root(target):
        return {"error": "Page outside allowed root"}
    if not target.is_file():
        return {"error": "Page not found"}
    if target.stat().st_size > _MAX_PAGE_SIZE:
        return {"error": f"Page exceeds {_MAX_PAGE_SIZE} bytes"}

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return {"error": "Page is not valid UTF-8 text"}
    except OSError as exc:
        return {"error": str(exc)}

    return {
        "path": str(target.relative_to(DOCS_ROOT)),
        "size": len(content.encode("utf-8")),
        "content": content,
    }


@mcp.tool
def docs_search_pages(
    query: str,
    extension: Optional[str] = ".md",
    max_results: int = 50,
) -> List[dict[str, Any]]:
    """Search documentation page contents for a query string.

    Args:
        query: Text to search for (literal substring match).
        extension: File extension filter (default ".md").
        max_results: Maximum number of matching lines to return (default 50).
    """
    ext_filter = extension.lower() if extension else None
    results: List[dict[str, Any]] = []
    limit = max(1, max_results)
    if DOCS_ROOT.is_dir():
        for entry in sorted(DOCS_ROOT.rglob("*")):
            if not entry.is_file():
                continue
            if ext_filter and not entry.name.lower().endswith(ext_filter):
                continue
            try:
                if entry.stat().st_size > _MAX_PAGE_SIZE:
                    continue
                text = entry.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for line_no, line in enumerate(text.splitlines(), start=1):
                if query.lower() in line.lower():
                    results.append({
                        "path": str(entry.relative_to(DOCS_ROOT)),
                        "line": line_no,
                        "match": line.strip(),
                    })
                    if len(results) >= limit:
                        return results
    return results


def _fetch_url(url: str) -> dict[str, Any]:
    """Fetch a single URL and return its text content."""
    try:
        with httpx.Client(timeout=30.0, follow_redirects=False) as client:
            response = client.get(url, headers={"User-Agent": "docs-mcp-server/1.0"})
            if 300 <= response.status_code < 400:
                return {
                    "error": f"Redirect (HTTP {response.status_code}) not followed"
                }
            if response.status_code >= 400:
                return {"error": f"HTTP {response.status_code}"}
            return {
                "url": str(response.url),
                "status": response.status_code,
                "content": response.text[:_MAX_PAGE_SIZE],
            }
    except httpx.RequestError as exc:
        return {"error": str(exc)}


if __name__ == "__main__":
    mcp.run()
