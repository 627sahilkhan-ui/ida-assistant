# Codebase MCP Server

MCP server exposing local file-system operations as standardized protocol tools. An
agent can list, read, search, and traverse files within a configured root directory
without direct shell access.

## Tools exposed

| Tool | Description |
|------|-------------|
| `codebase_list_files` | List files under a directory, optionally filtered by extension |
| `codebase_read_file` | Read the contents of a file |
| `codebase_search_files` | Grep-style text search across files |
| `codebase_get_tree` | Return a nested directory tree up to a depth limit |

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env to set CODEBASE_ROOT to your project directory

# 3. Run the server
python server.py
```

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `CODEBASE_ROOT` | `.` | Root directory the server is allowed to access |
| `CODEBASE_MAX_FILE_SIZE` | `200000` | Maximum bytes to read from a single file |
| `CODEBASE_ALLOWED_EXTENSIONS` | *(all)* | Comma-separated allowed extensions (optional restriction) |

## Safety

The server resolves every requested path and rejects anything outside `CODEBASE_ROOT`, preventing path-traversal access to files outside the allowed directory.

## Resume bullet

> Built a Codebase MCP server exposing file listing, read, grep-style search, and directory tree tools through the Model Context Protocol, with path-traversal guardrails to restrict access to a configured root directory.
