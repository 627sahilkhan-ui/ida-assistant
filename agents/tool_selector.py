"""Tool selector that chooses exact MCP tools and arguments for each PlanStep.

Supports chaining across steps: previous ToolResults are inspected so later
steps can automatically reuse keywords, issue titles, or filenames discovered
earlier in the workflow.
"""

from __future__ import annotations

import json
import re
from typing import Any

from agents.llm_client import LLMClient
from agents.models import PlanStep, ToolCall, ToolResult, ToolSpec

_SELECTOR_SYSTEM_PROMPT = """You are the tool-selection module of the Intelligent Development Assistant.
Select the best MCP tool and arguments to accomplish the current subtask.
You may use information from previous tool results to chain arguments.

Return strict JSON in this shape:
{
  "tool_name": "exact tool name from available tools",
  "arguments": { ... },
  "reason": "brief explanation of why this tool was chosen"
}"""

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "check", "commits", "commit",
    "context", "doc", "docs", "documentation", "fetch", "file", "files", "find",
    "for", "from", "get", "github", "grep", "guide", "help", "history", "in",
    "inspect", "is", "issue", "issues", "jira", "layout", "list", "locate", "me",
    "metadata", "my", "of", "on", "open", "page", "pages", "please", "pr", "prs",
    "project", "pull", "read", "recent", "related", "repo", "repository", "request",
    "requests", "search", "show", "structure", "tell", "the", "this", "ticket",
    "to", "tree", "using", "what", "where", "with", "about", "all", "and", "available",
    "code", "codebase", "folder", "folders", "look", "up", "into", "summary",
    "fix", "add", "update", "change", "remove", "create", "build", "make",
    "improve", "refactor", "bug", "broken", "crash", "error", "fails", "failing",
    "handle", "support", "implement", "write", "run", "test", "tests",
}
_QUOTED_RE = re.compile(r'["\']([^"\']{2,80})["\']')
_FILE_PATH_RE = re.compile(
    r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+|\b[\w.-]+\.(?:py|md|txt|json|yaml|yml|toml|cfg|ini)\b"
)
_JIRA_KEY_RE = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
_ISSUE_NUM_RE = re.compile(r"(?:issue|bug|ticket)\s*#?(\d+)|#(\d+)", re.IGNORECASE)
_PR_NUM_RE = re.compile(r"(?:pull\s*request|pr)\s*#?(\d+)", re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,}")


def _extract_search_query(
    text: str, prior_results: list[ToolResult], *, context_hint: str | None = None
) -> str:
    """Pick the best literal search string from the prompt or prior results."""
    quoted_matches = list(_QUOTED_RE.finditer(text))
    if quoted_matches:
        if context_hint and len(quoted_matches) > 1:
            # Choose the quoted phrase closest after a mention of the target server/domain.
            hint_lower = context_hint.lower()
            hint_pos = text.lower().find(hint_lower)
            if hint_pos != -1:
                after = [m for m in quoted_matches if m.start() >= hint_pos]
                if after:
                    return after[0].group(1).strip()
        return quoted_matches[0].group(1).strip()

    # Handle unquoted patterns like "search docs for MCP" (common on PowerShell 5.1).
    if context_hint:
        scoped = re.search(
            rf"\b{re.escape(context_hint)}\w*\b[^,;\n]{{0,24}}\b(?:for|about|matching)\s+([A-Za-z0-9_./-]+)",
            text,
            flags=re.IGNORECASE,
        )
        if scoped:
            term = scoped.group(1).strip(".,;:!?\"'")
            if term and term.lower() not in _STOPWORDS:
                return term

    # Prefer keywords directly in the user text.
    candidates = [
        w for w in _WORD_RE.findall(text)
        if w.lower() not in _STOPWORDS and not w.lower().startswith("http")
    ]
    if candidates:
        return candidates[0]

    # Chain from earlier GitHub/JIRA issue titles if available.
    for res in reversed(prior_results):
        if not res.ok:
            continue
        if isinstance(res.data, list) and res.data:
            first = res.data[0]
            if isinstance(first, dict):
                title = str(first.get("title") or first.get("summary") or "")
                chained = [w for w in _WORD_RE.findall(title) if w.lower() not in _STOPWORDS]
                if chained:
                    return chained[0]
        elif isinstance(res.data, dict):
            title = str(res.data.get("title") or res.data.get("summary") or "")
            chained = [w for w in _WORD_RE.findall(title) if w.lower() not in _STOPWORDS]
            if chained:
                return chained[0]

    return "MCP"


def _extract_first_int(pattern: re.Pattern[str], text: str) -> int | None:
    match = pattern.search(text)
    if not match:
        return None
    for group in match.groups():
        if group:
            return int(group)
    return None


def _summarize_prior_results(prior_results: list[ToolResult]) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for res in prior_results[-3:]:
        preview = json.dumps(res.data, ensure_ascii=False)[:600] if res.data is not None else ""
        summaries.append(
            {
                "tool_name": res.tool_name,
                "ok": res.ok,
                "error": res.error,
                "preview": preview,
            }
        )
    return summaries


class ToolSelector:
    """Selects a ToolCall (server, tool_name, arguments) for a given PlanStep."""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm or LLMClient(backend="heuristic")

    async def select(
        self,
        step: PlanStep,
        task: str,
        available_tools: list[ToolSpec],
        prior_results: list[ToolResult],
    ) -> ToolCall | None:
        """Choose the single best tool call for `step`."""
        by_name = {tool.name: tool for tool in available_tools}
        if not by_name:
            return None

        if self.llm.llm_enabled:
            chosen = await self._select_with_llm(step, task, available_tools, prior_results, by_name)
            if chosen is not None:
                return chosen

        return self._select_heuristic(step, task, prior_results, by_name)

    async def _select_with_llm(
        self,
        step: PlanStep,
        task: str,
        available_tools: list[ToolSpec],
        prior_results: list[ToolResult],
        by_name: dict[str, ToolSpec],
    ) -> ToolCall | None:
        user_prompt = (
            f"Overall task: {task}\n"
            f"Current step: {step.title} — {step.goal}\n"
            f"Preferred server: {step.preferred_server}\n\n"
            f"Previous tool results:\n{json.dumps(_summarize_prior_results(prior_results), indent=2)}\n\n"
            f"Available MCP tools:\n{json.dumps([t.to_prompt_dict() for t in available_tools], indent=2)}"
        )
        data = await self.llm.complete_json(_SELECTOR_SYSTEM_PROMPT, user_prompt)
        if not isinstance(data, dict):
            return None
        tool_name = str(data.get("tool_name") or "").strip()
        spec = by_name.get(tool_name)
        if spec is None:
            return None
        arguments = data.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}
        reason = str(data.get("reason") or f"Selected for step: {step.title}").strip()
        return ToolCall(server=spec.server, tool_name=spec.name, arguments=arguments, reason=reason)

    def _select_heuristic(
        self,
        step: PlanStep,
        task: str,
        prior_results: list[ToolResult],
        by_name: dict[str, ToolSpec],
    ) -> ToolCall | None:
        combined = f"{step.title} {step.goal} {task}"
        title_lower = step.title.lower()
        goal_lower = step.goal.lower()
        server = step.preferred_server

        def pick(name: str, args: dict[str, Any], reason: str) -> ToolCall | None:
            spec = by_name.get(name)
            if spec is None:
                return None
            return ToolCall(server=spec.server, tool_name=spec.name, arguments=args, reason=reason)

        # --- GitHub routing ---
        if server == "github":
            if "repository" in title_lower or "repo" in title_lower:
                return pick("github_get_repo", {}, "Fetch repository metadata")
            if "pull request" in title_lower:
                pr_num = _extract_first_int(_PR_NUM_RE, combined)
                if pr_num is not None:
                    return pick("github_get_pull_request", {"number": pr_num}, f"Fetch PR #{pr_num}")
                return pick("github_list_pull_requests", {"state": "all", "per_page": 10}, "List pull requests")
            if "commit" in title_lower:
                return pick("github_list_commits", {"per_page": 5}, "List recent commits")
            if "issue" in title_lower:
                issue_num = _extract_first_int(_ISSUE_NUM_RE, combined)
                if issue_num is not None and "fetch" in title_lower:
                    return pick("github_get_issue", {"number": issue_num}, f"Fetch issue #{issue_num}")
                return pick("github_list_issues", {"state": "all", "per_page": 10}, "List repository issues")

        # --- JIRA routing ---
        if server == "jira":
            jira_key = _JIRA_KEY_RE.search(combined)
            if jira_key and ("ticket" in title_lower or "fetch" in title_lower):
                return pick("jira_get_issue", {"issue_key": jira_key.group(0)}, f"Fetch JIRA issue {jira_key.group(0)}")
            if "project" in title_lower:
                return pick("jira_get_project", {"project_key": "PROJ"}, "Fetch JIRA project metadata")
            if "jql" in title_lower or "search" in title_lower:
                quoted = _QUOTED_RE.search(task)
                jql = quoted.group(1) if quoted else "ORDER BY updated DESC"
                return pick("jira_search_issues", {"jql": jql, "max_results": 10}, "Search JIRA issues with JQL")
            return pick("jira_list_issues", {"max_results": 10}, "List JIRA project issues")

        # --- Codebase routing ---
        if server == "codebase":
            if "structure" in title_lower or "tree" in title_lower:
                return pick("codebase_get_tree", {"directory": ".", "max_depth": 2}, "Inspect repository layout")
            if "read" in title_lower:
                match = _FILE_PATH_RE.search(f"{step.goal} {task}")
                file_path = match.group(0) if match else "README.md"
                return pick("codebase_read_file", {"file_path": file_path}, f"Read {file_path}")
            if "list" in title_lower:
                return pick("codebase_list_files", {"directory": "."}, "List files in repository root")
            query = _extract_search_query(task, prior_results, context_hint="codebase")
            return pick("codebase_search_files", {"query": query, "directory": ".", "max_results": 15}, f"Search codebase for '{query}'")

        # --- Docs routing ---
        if server == "docs":
            if "read" in title_lower:
                match = _FILE_PATH_RE.search(f"{step.goal} {task}")
                page = match.group(0) if match else "getting-started.md"
                page = page.replace("\\", "/")
                if page.startswith("docs/"):
                    page = page[len("docs/"):]
                return pick("docs_read_page", {"page_path": page}, f"Read documentation page {page}")
            if "list documentation pages" in title_lower or ("list" in title_lower and "search" not in title_lower):
                return pick("docs_list_pages", {}, "List available local documentation pages")
            query = _extract_search_query(task, prior_results, context_hint="docs")
            # If a previous step already listed doc pages, we still search directly.
            return pick("docs_search_pages", {"query": query, "max_results": 15}, f"Search documentation for '{query}'")

        # Generic fallback: pick first tool on preferred server or overall.
        for tool in by_name.values():
            if server and tool.server == server:
                return ToolCall(server=tool.server, tool_name=tool.name, arguments={}, reason=f"Fallback for {step.title}")
        if "search" in goal_lower and "codebase_search_files" in by_name:
            query = _extract_search_query(task, prior_results)
            return pick("codebase_search_files", {"query": query, "directory": "."}, f"Search codebase for '{query}'")
        first = next(iter(by_name.values()))
        return ToolCall(server=first.server, tool_name=first.name, arguments={}, reason="Fallback tool")
