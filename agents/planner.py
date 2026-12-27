"""Task planner that breaks a natural-language task into MCP-ready subtasks."""

from __future__ import annotations

import json
import re

from agents.llm_client import LLMClient
from agents.models import PlanStep, ToolSpec

_PLANNER_SYSTEM_PROMPT = """You are the planning module of the Intelligent Development Assistant.
Break the user's software development task into a short, ordered list of subtasks
that can be answered by calling the available MCP tools.

Return strict JSON in this shape:
{
  "steps": [
    {
      "title": "Short step title",
      "goal": "What to fetch or inspect in this step",
      "preferred_server": "github | codebase | docs | jira | null"
    }
  ]
}
Keep it between 1 and {max_steps} concrete steps. Only reference servers that
exist in the available tools list."""

_FILE_PATH_RE = re.compile(
    r"(?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]+|\b[\w.-]+\.(?:py|md|txt|json|yaml|yml|toml|cfg|ini)\b"
)
_JIRA_KEY_RE = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
_ISSUE_NUM_RE = re.compile(r"(?:issue|bug|ticket)\s*#?(\d+)|#(\d+)", re.IGNORECASE)
_PR_NUM_RE = re.compile(r"(?:pull\s*request|pr)\s*#?(\d+)", re.IGNORECASE)


class TaskPlanner:
    """Produces ordered PlanSteps using an LLM when configured, else heuristics."""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm or LLMClient(backend="heuristic")

    async def plan(
        self,
        task: str,
        available_tools: list[ToolSpec],
        *,
        max_steps: int = 6,
    ) -> list[PlanStep]:
        """Generate ordered subtasks for the given user task."""
        limit = max(1, max_steps)
        if self.llm.llm_enabled:
            llm_steps = await self._plan_with_llm(task, available_tools, limit)
            if llm_steps:
                return llm_steps
        return self._plan_heuristic(task, available_tools, limit)

    async def _plan_with_llm(
        self,
        task: str,
        available_tools: list[ToolSpec],
        max_steps: int,
    ) -> list[PlanStep] | None:
        tool_catalog = [tool.to_prompt_dict() for tool in available_tools]
        user_prompt = (
            f"Task: {task}\n\n"
            f"Available MCP tools:\n{json.dumps(tool_catalog, indent=2)}"
        )
        data = await self.llm.complete_json(
            _PLANNER_SYSTEM_PROMPT.replace("{max_steps}", str(max_steps)),
            user_prompt,
        )
        if not isinstance(data, dict):
            return None
        raw_steps = data.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            return None

        known_servers = {t.server for t in available_tools}
        steps: list[PlanStep] = []
        for idx, item in enumerate(raw_steps[:max_steps], start=1):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or f"Step {idx}").strip()
            goal = str(item.get("goal") or task).strip()
            pref = item.get("preferred_server")
            if isinstance(pref, str):
                pref = pref.strip().lower()
                if pref not in known_servers:
                    pref = None
            else:
                pref = None
            steps.append(PlanStep(step_id=idx, title=title, goal=goal, preferred_server=pref))
        return steps or None

    def _plan_heuristic(
        self,
        task: str,
        available_tools: list[ToolSpec],
        max_steps: int,
    ) -> list[PlanStep]:
        lower = task.lower()
        servers = {tool.server for tool in available_tools}
        steps: list[PlanStep] = []

        def add(title: str, goal: str, server: str) -> None:
            if server in servers and len(steps) < max_steps:
                steps.append(
                    PlanStep(
                        step_id=len(steps) + 1,
                        title=title,
                        goal=goal,
                        preferred_server=server,
                    )
                )

        # --- GitHub intent ---
        if "github" in servers:
            if any(k in lower for k in ("repo", "repository", "metadata", "stars", "forks", "branch")):
                add("Inspect GitHub repository", f"Fetch repository metadata for: {task}", "github")
            if _PR_NUM_RE.search(task):
                add("Fetch GitHub pull request", f"Retrieve the referenced pull request in: {task}", "github")
            elif any(k in lower for k in ("pull request", "prs", " pr " , "pr,", "pr.")):
                add("List GitHub pull requests", f"List pull requests relevant to: {task}", "github")
            if _ISSUE_NUM_RE.search(task) and not _PR_NUM_RE.search(task):
                add("Fetch GitHub issue", f"Retrieve the referenced GitHub issue in: {task}", "github")
            elif any(k in lower for k in ("issue", "issues", "bug", "github")):
                add("List GitHub issues", f"List GitHub issues relevant to: {task}", "github")
            if any(k in lower for k in ("commit", "commits", "history", "recent change")):
                add("List recent GitHub commits", f"Fetch recent commits for: {task}", "github")

        # --- JIRA intent ---
        if "jira" in servers:
            if _JIRA_KEY_RE.search(task):
                add("Fetch JIRA ticket", f"Fetch JIRA issue details mentioned in: {task}", "jira")
            elif "jql" in lower:
                add("Search JIRA with JQL", f"Run a JIRA JQL search for: {task}", "jira")
            elif any(k in lower for k in ("jira", "ticket", "sprint", "backlog", "atlassian")):
                add("List JIRA issues", f"List JIRA issues or project info for: {task}", "jira")
            if "jira" in lower and any(k in lower for k in ("project", "metadata", "lead")):
                add("Inspect JIRA project", f"Fetch JIRA project metadata for: {task}", "jira")

        # --- Codebase intent ---
        if "codebase" in servers:
            if any(k in lower for k in ("tree", "structure", "layout", "folders", "architecture")):
                add("Inspect codebase structure", f"Get directory tree for: {task}", "codebase")
            file_matches = _FILE_PATH_RE.findall(task)
            md_files = [m for m in file_matches if m.lower().endswith(".md") and "docs/" in m.lower()]
            code_files = [m for m in file_matches if m not in md_files]
            if code_files:
                add("Read codebase file", f"Read file {code_files[0]} referenced in: {task}", "codebase")
            if any(k in lower for k in ("list file", "files in", "list files", "what files")):
                add("List codebase files", f"List files in the codebase for: {task}", "codebase")
            if any(k in lower for k in ("search", "find", "grep", "where", "codebase", "related file", "locate")):
                add("Search codebase", f"Search codebase files relevant to: {task}", "codebase")

        # --- Docs intent ---
        if "docs" in servers:
            md_doc_matches = [
                m for m in _FILE_PATH_RE.findall(task)
                if m.lower().endswith(".md") and "readme" not in m.lower()
            ]
            if md_doc_matches:
                add("Read documentation page", f"Read documentation page {md_doc_matches[0]}", "docs")
            elif any(k in lower for k in ("list doc", "list page", "what doc", "available doc")):
                add("List documentation pages", f"List available documentation pages for: {task}", "docs")
            elif any(k in lower for k in ("doc", "docs", "documentation", "guide", "manual", "reference")):
                add("List and search documentation", f"Search documentation for context on: {task}", "docs")
                add("List documentation pages", f"List available documentation pages for: {task}", "docs")

        # Deduplicate while preserving order.
        unique_steps: list[PlanStep] = []
        seen_titles: set[str] = set()
        for step in steps:
            key = f"{step.preferred_server}:{step.title}"
            if key in seen_titles:
                continue
            seen_titles.add(key)
            unique_steps.append(
                PlanStep(
                    step_id=len(unique_steps) + 1,
                    title=step.title,
                    goal=step.goal,
                    preferred_server=step.preferred_server,
                )
            )

        # Fallback: inspect codebase structure so any vague prompt still gets grounded context.
        if not unique_steps:
            if "codebase" in servers:
                unique_steps.append(
                    PlanStep(1, "Inspect codebase structure", f"Inspect directory tree for: {task}", "codebase")
                )
                unique_steps.append(
                    PlanStep(2, "Search codebase", f"Search codebase for context on: {task}", "codebase")
                )
            elif available_tools:
                first_server = available_tools[0].server
                unique_steps.append(
                    PlanStep(1, f"Query {first_server} server", task, first_server)
                )

        return unique_steps[:max_steps]
