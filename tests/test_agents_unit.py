"""Unit tests for Phase 2 agent modules (no network or API keys required)."""

from __future__ import annotations

import asyncio
import unittest
from typing import Any

from agents.executor import DevelopmentAgent
from agents.llm_client import LLMClient, _extract_json_block
from agents.mcp_client import _extract_mcp_payload
from agents.models import PlanStep, ToolResult, ToolSpec
from agents.planner import TaskPlanner
from agents.tool_selector import ToolSelector


def _sample_tools() -> list[ToolSpec]:
    return [
        ToolSpec("github", "github_get_repo", "Get repo metadata"),
        ToolSpec("github", "github_list_issues", "List issues"),
        ToolSpec("github", "github_get_issue", "Get one issue"),
        ToolSpec("github", "github_list_pull_requests", "List PRs"),
        ToolSpec("github", "github_get_pull_request", "Get one PR"),
        ToolSpec("github", "github_list_commits", "List commits"),
        ToolSpec("codebase", "codebase_list_files", "List files"),
        ToolSpec("codebase", "codebase_read_file", "Read file"),
        ToolSpec("codebase", "codebase_search_files", "Search files"),
        ToolSpec("codebase", "codebase_get_tree", "Directory tree"),
        ToolSpec("docs", "docs_list_pages", "List docs"),
        ToolSpec("docs", "docs_read_page", "Read doc page"),
        ToolSpec("docs", "docs_search_pages", "Search docs"),
        ToolSpec("jira", "jira_list_issues", "List JIRA issues"),
        ToolSpec("jira", "jira_get_issue", "Get JIRA issue"),
        ToolSpec("jira", "jira_search_issues", "Search JIRA via JQL"),
        ToolSpec("jira", "jira_get_project", "Get JIRA project"),
    ]


class _FakeManager:
    """In-memory stand-in for MCPManager used in unit tests."""

    def __init__(self, tools: list[ToolSpec], responses: dict[str, ToolResult]) -> None:
        self._tools = tools
        self._responses = responses
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def list_tools(self) -> list[ToolSpec]:
        return list(self._tools)

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> ToolResult:
        args = arguments or {}
        self.calls.append((tool_name, args))
        if tool_name in self._responses:
            return self._responses[tool_name]
        return ToolResult("fake", tool_name, args, True, [], None)


class _FakeLLM(LLMClient):
    """Fake LLM returning scripted JSON and text responses."""

    def __init__(self, json_replies: list[Any], text_reply: str = "LLM summary") -> None:
        self.backend = "gemini"
        self.gemini_api_key = "fake"
        self._json_replies = list(json_replies)
        self._text_reply = text_reply

    async def complete_json(self, system_prompt: str, user_prompt: str) -> Any | None:
        return self._json_replies.pop(0) if self._json_replies else None

    async def complete_text(self, system_prompt: str, user_prompt: str) -> str | None:
        return self._text_reply


class TestPhase2Helpers(unittest.TestCase):
    def test_extract_json_block_fenced_and_raw(self) -> None:
        self.assertEqual(_extract_json_block('{"a": 1}'), {"a": 1})
        self.assertEqual(
            _extract_json_block("Here you go:\n```json\n{\"steps\": []}\n```"),
            {"steps": []},
        )
        self.assertEqual(_extract_json_block("note: [1, 2, 3] done"), [1, 2, 3])

    def test_extract_mcp_payload_normalizes_errors_and_empty_lists(self) -> None:
        ok, data, err = _extract_mcp_payload(
            {"isError": False, "content": [], "structuredContent": {"result": []}}
        )
        self.assertTrue(ok)
        self.assertEqual(data, [])
        self.assertIsNone(err)

        ok, data, err = _extract_mcp_payload(
            {"isError": False, "content": [{"type": "text", "text": '{"error": "bad auth"}'}]}
        )
        self.assertFalse(ok)
        self.assertEqual(err, "bad auth")

        ok, data, err = _extract_mcp_payload(
            {"isError": False, "content": [{"type": "text", "text": '[{"error": "not found"}]'}]}
        )
        self.assertFalse(ok)
        self.assertEqual(err, "not found")

    def test_llm_client_falls_back_to_heuristic(self) -> None:
        client = LLMClient(backend="heuristic")
        self.assertEqual(client.backend, "heuristic")
        self.assertFalse(client.llm_enabled)


class TestPlannerAndSelector(unittest.IsolatedAsyncioTestCase):
    async def test_multi_server_heuristic_plan(self) -> None:
        planner = TaskPlanner()
        tools = _sample_tools()
        steps = await planner.plan(
            "List GitHub issues, search codebase for login, and check docs",
            tools,
            max_steps=6,
        )
        servers = [s.preferred_server for s in steps]
        self.assertIn("github", servers)
        self.assertIn("codebase", servers)
        self.assertIn("docs", servers)

    async def test_selector_chains_keyword_from_prior_issue(self) -> None:
        selector = ToolSelector()
        tools = _sample_tools()
        prior = [
            ToolResult(
                server="github",
                tool_name="github_list_issues",
                arguments={"state": "all"},
                ok=True,
                data=[{"number": 7, "title": "Fix authentication timeout", "state": "open"}],
            )
        ]
        step = PlanStep(2, "Search codebase", "Search related files", "codebase")
        call = await selector.select(step, "List GitHub issues", tools, prior)
        self.assertIsNotNone(call)
        assert call is not None
        self.assertEqual(call.tool_name, "codebase_search_files")
        self.assertEqual(call.arguments["query"], "authentication")

    async def test_selector_extracts_issue_pr_and_jira_keys(self) -> None:
        selector = ToolSelector()
        tools = _sample_tools()

        issue_call = await selector.select(
            PlanStep(1, "Fetch GitHub issue", "Get issue", "github"),
            "Check GitHub issue #42",
            tools,
            [],
        )
        assert issue_call is not None
        self.assertEqual(issue_call.tool_name, "github_get_issue")
        self.assertEqual(issue_call.arguments["number"], 42)

        pr_call = await selector.select(
            PlanStep(1, "Fetch GitHub pull request", "Get PR", "github"),
            "Review PR #9",
            tools,
            [],
        )
        assert pr_call is not None
        self.assertEqual(pr_call.tool_name, "github_get_pull_request")
        self.assertEqual(pr_call.arguments["number"], 9)

        jira_call = await selector.select(
            PlanStep(1, "Fetch JIRA ticket", "Get ticket", "jira"),
            "Inspect PROJ-123 status",
            tools,
            [],
        )
        assert jira_call is not None
        self.assertEqual(jira_call.tool_name, "jira_get_issue")
        self.assertEqual(jira_call.arguments["issue_key"], "PROJ-123")

    async def test_agent_loop_with_fake_manager_and_heuristic(self) -> None:
        tools = _sample_tools()
        manager = _FakeManager(
            tools,
            responses={
                "github_get_repo": ToolResult(
                    "github", "github_get_repo", {}, True, {"full_name": "demo/repo"}
                ),
                "github_list_commits": ToolResult(
                    "github",
                    "github_list_commits",
                    {"per_page": 5},
                    True,
                    [{"sha": "1234567890", "message": "init", "author": "Sahil"}],
                ),
            },
        )
        agent = DevelopmentAgent(backend="heuristic")
        result = await agent.run_with_manager(
            "Inspect GitHub repo metadata and recent commits",
            manager,  # type: ignore[arg-type]
            max_steps=4,
        )
        called = [name for name, _ in manager.calls]
        self.assertIn("github_get_repo", called)
        self.assertIn("github_list_commits", called)
        self.assertIn("demo/repo", result.summary)

    async def test_agent_loop_uses_llm_when_provided(self) -> None:
        tools = _sample_tools()
        fake_llm = _FakeLLM(
            json_replies=[
                {"steps": [{"title": "Get repo", "goal": "Repo info", "preferred_server": "github"}]},
                {"tool_name": "github_get_repo", "arguments": {}, "reason": "Need repo metadata"},
            ],
            text_reply="Grounded LLM summary",
        )
        manager = _FakeManager(
            tools,
            responses={
                "github_get_repo": ToolResult(
                    "github", "github_get_repo", {}, True, {"full_name": "demo/repo"}
                )
            },
        )
        agent = DevelopmentAgent(llm=fake_llm)
        result = await agent.run_with_manager(
            "Summarize my repository",
            manager,  # type: ignore[arg-type]
        )
        self.assertEqual(result.backend, "gemini")
        self.assertEqual(result.summary, "Grounded LLM summary")
        self.assertEqual(len(result.trace), 1)
        self.assertEqual(result.trace[0].tool_call.tool_name, "github_get_repo")


if __name__ == "__main__":
    unittest.main()
