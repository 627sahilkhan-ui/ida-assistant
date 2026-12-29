export const MCP_TOOLS = [
  // GitHub (8)
  { server: 'github', name: 'github_list_issues', mode: 'read', description: 'List issues for the configured repository (filters out PRs).', params: ['state?', 'labels?', 'per_page?'] },
  { server: 'github', name: 'github_get_issue', mode: 'read', description: 'Fetch a single GitHub issue by its number.', params: ['number'] },
  { server: 'github', name: 'github_list_pull_requests', mode: 'read', description: 'List pull requests for the configured repository.', params: ['state?', 'per_page?'] },
  { server: 'github', name: 'github_get_pull_request', mode: 'read', description: 'Fetch a single pull request by its number.', params: ['number'] },
  { server: 'github', name: 'github_list_commits', mode: 'read', description: 'List recent commits on a branch.', params: ['branch?', 'per_page?'] },
  { server: 'github', name: 'github_get_repo', mode: 'read', description: 'Get metadata for the configured repository.', params: [] },
  { server: 'github', name: 'github_create_issue', mode: 'write', description: 'Create a new issue in the GitHub repository.', params: ['title', 'body?', 'labels?'] },
  { server: 'github', name: 'github_comment_issue', mode: 'write', description: 'Post a comment on an existing issue or pull request.', params: ['number', 'body'] },

  // Codebase (5)
  { server: 'codebase', name: 'codebase_list_files', mode: 'read', description: 'List files under a directory inside CODEBASE_ROOT.', params: ['directory?', 'extension?'] },
  { server: 'codebase', name: 'codebase_read_file', mode: 'read', description: 'Read UTF-8 file contents (path-traversal guarded, size capped).', params: ['file_path'] },
  { server: 'codebase', name: 'codebase_write_file', mode: 'write', description: 'Safely create or overwrite a file inside CODEBASE_ROOT.', params: ['file_path', 'content'] },
  { server: 'codebase', name: 'codebase_search_files', mode: 'read', description: 'Grep-style substring search skipping .git/.venv/node_modules.', params: ['query', 'directory?', 'extension?', 'max_results?'] },
  { server: 'codebase', name: 'codebase_get_tree', mode: 'read', description: 'Return a nested directory tree up to max_depth.', params: ['directory?', 'max_depth?'] },

  // Docs (3)
  { server: 'docs', name: 'docs_list_pages', mode: 'read', description: 'List documentation pages from DOCS_ROOT.', params: ['extension?'] },
  { server: 'docs', name: 'docs_read_page', mode: 'read', description: 'Read a local page or fail-closed allowlisted public URL.', params: ['page_path'] },
  { server: 'docs', name: 'docs_search_pages', mode: 'read', description: 'Case-insensitive substring search across docs.', params: ['query', 'extension?', 'max_results?'] },

  // JIRA (6)
  { server: 'jira', name: 'jira_list_issues', mode: 'read', description: 'List issues for a JIRA project with optional JQL filter.', params: ['project?', 'jql?', 'max_results?'] },
  { server: 'jira', name: 'jira_get_issue', mode: 'read', description: 'Fetch a single JIRA issue by key (e.g. KAN-1).', params: ['issue_key'] },
  { server: 'jira', name: 'jira_search_issues', mode: 'read', description: 'Search JIRA issues via /rest/api/3/search/jql.', params: ['jql', 'max_results?'] },
  { server: 'jira', name: 'jira_get_project', mode: 'read', description: 'Get project metadata (defaults to JIRA_PROJECT).', params: ['project_key?'] },
  { server: 'jira', name: 'jira_create_issue', mode: 'write', description: 'Create a JIRA issue (auto-converts plain text to ADF).', params: ['summary', 'description?', 'project_key?', 'issuetype?'] },
  { server: 'jira', name: 'jira_add_comment', mode: 'write', description: 'Add a comment to a JIRA issue (auto-converts plain text to ADF).', params: ['issue_key', 'body'] },
]

export const BUNDLED_DOCS = [
  {
    name: 'getting-started.md',
    path: 'getting-started.md',
    title: 'Getting Started',
    content: `# Getting Started

The Intelligent Development Assistant (ida-assistant) connects GitHub, JIRA, a local codebase, and documentation through **Model Context Protocol (MCP)** servers.

## Four Phases
- **Phase 1 — MCP Servers:** 4 standalone stdio servers exposing 22 standardized tools.
- **Phase 2 — Agent Framework:** Planner, tool selector with context chaining, stdio JSON-RPC client, and hybrid Gemini/heuristic executor.
- **Phase 3 — LangGraph Workflow:** Stateful \`Planner -> Human Approval -> Coder <-> Tester -> Documenter\` graph with diff previews, checkpoints, and automatic retry loops.
- **Phase 4 — Vercel Web Console:** Live serverless dashboard exposing GitHub, JIRA, Docs, Gemini agent runner, tool registry, and interactive workflow demo.`,
  },
  {
    name: 'architecture.md',
    path: 'architecture.md',
    title: 'System Architecture',
    content: `# System Architecture

\`\`\`text
User Request (Web UI / CLI)
   -> Agent Layer (Planner + Tool Selector + Gemini)
      -> Integration Layer (MCP: GitHub, Codebase, Docs, JIRA — 22 tools)
      -> Workflow Layer (LangGraph: Approval -> Coder <-> Tester -> Documenter)
   -> Grounded Summary + Execution Trace
\`\`\`

## Guardrails & Security
- Path-traversal protection (\`_is_within_root\`) blocks writes/reads outside \`CODEBASE_ROOT\`.
- Protected directories (\`.git\`, \`.venv\`, \`__pycache__\`, \`node_modules\`) are skipped and write-blocked.
- Docs URL fetching **fails closed** when \`DOCS_ALLOWED_URLS\` is empty and disables HTTP redirects.
- Public web write actions (\`github_create_issue\`, \`jira_create_issue\`, comments) require \`IDA_WRITE_PASSCODE\`.`,
  },
  {
    name: 'api-endpoints.md',
    path: 'api-endpoints.md',
    title: 'Web Console API Endpoints',
    content: `# Vercel Serverless API Endpoints

| Route | Method | Purpose |
|-------|--------|---------|
| \`/api/status\` | GET | Live configuration & integration health (no secrets exposed) |
| \`/api/tools\` | GET | Full 22-tool MCP registry |
| \`/api/github\` | GET | Live repo metadata, commits, issues, and PRs |
| \`/api/jira\` | GET | Live project metadata and issues via JIRA REST API v3 |
| \`/api/docs\` | GET | List/search/read bundled documentation pages |
| \`/api/agent\` | POST | Gemini-powered multi-tool task runner with execution trace |
| \`/api/workflow\` | POST | Interactive Phase 3 Planner -> Approval -> Coder <-> Tester demo |
| \`/api/write\` | POST | Passcode-protected GitHub & JIRA write actions |`,
  },
]
