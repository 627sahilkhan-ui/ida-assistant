# Docs MCP Server

MCP server fetching documentation pages from a local folder (markdown/text files)
or configured public URLs, exposing them as standardized protocol tools so an
agent can read documentation without leaving its tool surface.

## Tools exposed

| Tool | Description |
|------|-------------|
| `docs_list_pages` | List documentation pages from the local docs root |
| `docs_read_page` | Read a single documentation page by name or URL |
| `docs_search_pages` | Search page contents for a query string |

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env to set DOCS_ROOT and optionally DOCS_ALLOWED_URLS

# 3. Run the server
python server.py
```

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DOCS_ROOT` | `docs` | Local folder containing documentation files |
| `DOCS_MAX_PAGE_SIZE` | `200000` | Maximum bytes to read from a single page |
| `DOCS_ALLOWED_URLS` | *(none)* | Comma-separated list of allowed public URLs to fetch |

## Resume bullet

> Built a Docs MCP server exposing documentation page listing, reading, and text search through the Model Context Protocol, supporting both local markdown files and configured public URLs.
