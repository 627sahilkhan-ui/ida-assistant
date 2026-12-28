"""Codebase MCP Server

Exposes local file-system operations as Model Context Protocol tools so that an
agent can search and read files within a configured root directory without
direct shell access.

Tools:
- codebase_list_files - List files under a directory, optionally filtered by extension.
- codebase_read_file - Read the contents of a file.
- codebase_write_file - Safely write or update a file inside CODEBASE_ROOT.
- codebase_search_files - Grep-style text search across files.
- codebase_get_tree - Return a directory tree up to a depth limit.

Environment variables:
- CODEBASE_ROOT - Root directory the server is allowed to access (default: current directory).
- CODEBASE_MAX_FILE_SIZE - Maximum bytes to read from a single file (default 200_000).
- CODEBASE_ALLOWED_EXTENSIONS - Comma-separated allowed extensions (optional restriction).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, List, Optional

from dotenv import load_dotenv
from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv(Path(__file__).resolve().parent / ".env")

CODEBASE_ROOT = Path(os.getenv("CODEBASE_ROOT", ".")).expanduser().resolve()
MAX_FILE_SIZE = int(os.getenv("CODEBASE_MAX_FILE_SIZE", "200000"))
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules"}
_allowed_env = os.getenv("CODEBASE_ALLOWED_EXTENSIONS", "")
ALLOWED_EXTENSIONS = (
    {e.strip().lower() for e in _allowed_env.split(",") if e.strip()}
    if _allowed_env
    else None
)


def _is_allowed(path: Path) -> bool:
    if ALLOWED_EXTENSIONS is None:
        return True
    return path.suffix.lower() in ALLOWED_EXTENSIONS or path.is_dir()


# ---------------------------------------------------------------------------
# FastMCP application
# ---------------------------------------------------------------------------

mcp = FastMCP(name="codebase-mcp-server")


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------


@mcp.tool
def codebase_list_files(
    directory: str = ".",
    extension: Optional[str] = None,
) -> List[dict[str, Any]]:
    """List files under a directory within the codebase root.

    Args:
        directory: Relative path from CODEBASE_ROOT (default root).
        extension: File extension filter (e.g. ".py", ".md"). Optional.
    """
    target = (CODEBASE_ROOT / directory).resolve()
    if not _is_within_root(target):
        return [{"error": "Directory outside allowed root"}]
    if not target.is_dir():
        return [{"error": "Directory not found or not a directory"}]

    ext_filter = extension.lower() if extension else None
    results: List[dict[str, Any]] = []
    try:
        entries = sorted(target.iterdir())
    except OSError as exc:
        return [{"error": str(exc)}]

    for entry in entries:
        if ext_filter and not entry.name.lower().endswith(ext_filter):
            continue
        if ALLOWED_EXTENSIONS and entry.is_file() and not _is_allowed(entry):
            continue
        results.append({
            "name": entry.name,
            "path": str(entry.relative_to(CODEBASE_ROOT)),
            "is_dir": entry.is_dir(),
            "size": entry.stat().st_size if entry.is_file() else None,
        })
    return results


@mcp.tool
def codebase_read_file(file_path: str) -> dict[str, Any]:
    """Read the contents of a file within the codebase root.

    Args:
        file_path: Relative path from CODEBASE_ROOT.
    """
    target = (CODEBASE_ROOT / file_path).resolve()
    if not _is_within_root(target):
        return {"error": "File outside allowed root"}
    if not target.is_file():
        return {"error": "Not a file"}
    if target.stat().st_size > MAX_FILE_SIZE:
        return {"error": f"File exceeds {MAX_FILE_SIZE} bytes"}

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return {"error": "File is not valid UTF-8 text"}
    except OSError as exc:
        return {"error": str(exc)}

    return {
        "path": str(target.relative_to(CODEBASE_ROOT)),
        "size": len(content.encode("utf-8")),
        "content": content,
    }


@mcp.tool
def codebase_write_file(file_path: str, content: str) -> dict[str, Any]:
    """Safely create or overwrite a UTF-8 text file within CODEBASE_ROOT.

    Args:
        file_path: Relative path from CODEBASE_ROOT.
        content: Full UTF-8 text content to write.
    """
    target = (CODEBASE_ROOT / file_path).resolve()
    if not _is_within_root(target):
        return {"error": "File outside allowed root"}
    if target == CODEBASE_ROOT or target.is_dir():
        return {"error": "Path must refer to a file"}

    rel_parts = target.relative_to(CODEBASE_ROOT).parts
    if any(part in SKIP_DIRS for part in rel_parts):
        return {"error": "Writing inside protected directory is not allowed"}
    if ALLOWED_EXTENSIONS and target.suffix.lower() not in ALLOWED_EXTENSIONS:
        return {"error": f"Extension '{target.suffix}' is not allowed"}

    encoded = content.encode("utf-8")
    if len(encoded) > MAX_FILE_SIZE:
        return {"error": f"Content exceeds {MAX_FILE_SIZE} bytes"}

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    except OSError as exc:
        return {"error": str(exc)}

    return {
        "path": str(target.relative_to(CODEBASE_ROOT)),
        "bytes_written": len(encoded),
        "status": "written",
    }


@mcp.tool
def codebase_search_files(
    query: str,
    directory: str = ".",
    extension: Optional[str] = None,
    max_results: int = 50,
) -> List[dict[str, Any]]:
    """Search for text across files in the codebase root (grep-style).

    Args:
        query: Text to search for (literal substring match).
        directory: Relative directory from CODEBASE_ROOT to search (default root).
        extension: File extension filter (e.g. ".py"). Optional.
        max_results: Maximum number of matching lines to return (default 50).
    """
    target = (CODEBASE_ROOT / directory).resolve()
    if not _is_within_root(target):
        return [{"error": "Directory outside allowed root"}]
    if not target.is_dir():
        return [{"error": "Directory not found or not a directory"}]

    ext_filter = extension.lower() if extension else None
    results: List[dict[str, Any]] = []
    limit = max(1, max_results)

    for entry in sorted(target.rglob("*")):
        rel_parts = entry.relative_to(CODEBASE_ROOT).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if not entry.is_file():
            continue
        if ext_filter and not entry.name.lower().endswith(ext_filter):
            continue
        if ALLOWED_EXTENSIONS and not _is_allowed(entry):
            continue
        try:
            if entry.stat().st_size > MAX_FILE_SIZE:
                continue
            text = entry.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_no, line in enumerate(text.splitlines(), start=1):
            if query in line:
                results.append({
                    "path": str(entry.relative_to(CODEBASE_ROOT)),
                    "line": line_no,
                    "match": line.strip(),
                })
                if len(results) >= limit:
                    return results
    return results


@mcp.tool
def codebase_get_tree(directory: str = ".", max_depth: int = 3) -> dict[str, Any]:
    """Return a nested directory tree up to max_depth.

    Args:
        directory: Relative path from CODEBASE_ROOT (default root).
        max_depth: Maximum recursion depth (default 3).
    """
    target = (CODEBASE_ROOT / directory).resolve()
    if not _is_within_root(target):
        return {"error": "Directory outside allowed root"}
    if not target.exists():
        return {"error": "Path not found"}

    def build(path: Path, depth: int) -> dict[str, Any]:
        node: dict[str, Any] = {
            "name": path.name or str(path),
            "path": str(path.relative_to(CODEBASE_ROOT)),
            "is_dir": path.is_dir(),
        }
        if path.is_dir() and depth < max_depth:
            children = []
            try:
                entries = sorted(path.iterdir())
            except OSError:
                entries = []
            for entry in entries:
                if entry.is_dir() and entry.name in SKIP_DIRS:
                    continue
                if ALLOWED_EXTENSIONS and entry.is_file() and not _is_allowed(entry):
                    continue
                children.append(build(entry, depth + 1))
            node["children"] = children
        elif path.is_file():
            node["size"] = path.stat().st_size
        return node

    return build(target, 0)


def _is_within_root(path: Path) -> bool:
    try:
        path.relative_to(CODEBASE_ROOT)
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    mcp.run()
