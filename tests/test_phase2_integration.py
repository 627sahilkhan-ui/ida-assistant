"""Live stdio integration tests for Phase 2 against Phase 1 MCP servers.

Tests local/offline servers (codebase, docs, jira unconfigured) so the suite
runs reliably without network access or external API keys.
"""

from __future__ import annotations

import unittest

from agents.executor import DevelopmentAgent
from agents.mcp_client import MCPManager


class TestPhase2LiveStdioIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_tool_discovery_all_four_servers(self) -> None:
        async with MCPManager() as manager:
            names = {tool.name for tool in manager.list_tools()}
        self.assertEqual(len(names), 22)
        for expected in (
            "github_get_repo",
            "github_create_issue",
            "github_comment_issue",
            "codebase_search_files",
            "codebase_write_file",
            "docs_read_page",
            "jira_get_project",
            "jira_create_issue",
            "jira_add_comment",
        ):
            self.assertIn(expected, names)

    async def test_end_to_end_codebase_docs_and_jira_graceful_error(self) -> None:
        agent = DevelopmentAgent(backend="heuristic")
        result = await agent.run_task(
            "Inspect codebase structure, search codebase for \"load_dotenv\", search docs for \"MCP\", and check JIRA project",
            server_names=["codebase", "docs", "jira"],
            max_steps=6,
        )
        tool_names = [step.tool_call.tool_name for step in result.trace]
        self.assertIn("codebase_get_tree", tool_names)
        self.assertIn("codebase_search_files", tool_names)
        self.assertIn("docs_search_pages", tool_names)
        self.assertIn("jira_get_project", tool_names)

        by_tool = {step.tool_call.tool_name: step.tool_result for step in result.trace}
        self.assertTrue(by_tool["codebase_get_tree"].ok)
        self.assertTrue(by_tool["codebase_search_files"].ok)
        self.assertTrue(by_tool["docs_search_pages"].ok)
        # JIRA may be unconfigured (offline) or configured locally; verify it returns a clean result.
        jira_res = by_tool["jira_get_project"]
        if not jira_res.ok:
            err = str(jira_res.error).lower()
            self.assertTrue(
                any(token in err for token in ("not configured", "not allowed", "no project", "error")),
                f"Unexpected JIRA error: {jira_res.error}",
            )


if __name__ == "__main__":
    unittest.main()
