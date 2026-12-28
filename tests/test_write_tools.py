"""Unit tests for GitHub and JIRA MCP write tools (mocked, no live writes)."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, Path(rel_path).resolve())
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestGitHubWriteTools(unittest.IsolatedAsyncioTestCase):
    async def test_create_issue_and_comment(self) -> None:
        gh = _load_module("gh_write_test", "mcp_servers/github_server/server.py")
        gh.GITHUB_TOKEN = "fake-token"
        gh.GITHUB_OWNER = "demo-org"
        gh.GITHUB_REPO = "demo-repo"
        captured: list[tuple[str, str, dict | None]] = []

        async def mock_request(method, path, params=None, json_body=None):
            captured.append((method, path, json_body))
            if path.endswith("/comments"):
                return {
                    "id": 99,
                    "body": json_body["body"],
                    "html_url": "https://github.com/demo-org/demo-repo/issues/7#issuecomment-99",
                    "created_at": "2026-12-28T00:00:00Z",
                    "user": {"login": "tester"},
                }
            return {
                "number": 7,
                "title": json_body["title"],
                "state": "open",
                "labels": [{"name": lbl} for lbl in json_body.get("labels", [])],
                "html_url": "https://github.com/demo-org/demo-repo/issues/7",
                "created_at": "2026-12-28T00:00:00Z",
                "user": {"login": "tester"},
            }

        gh._request = mock_request

        # Validation checks
        self.assertIn("error", await gh.github_create_issue("   "))
        self.assertIn("error", await gh.github_comment_issue(0, "hi"))
        self.assertIn("error", await gh.github_comment_issue(7, "   "))

        created = await gh.github_create_issue("Bug title", "Details", ["bug", "  "])
        self.assertEqual(created["number"], 7)
        self.assertEqual(created["labels"], ["bug"])
        self.assertEqual(captured[0][0], "POST")
        self.assertEqual(captured[0][1], "/repos/demo-org/demo-repo/issues")

        comment = await gh.github_comment_issue(7, "Working on this")
        self.assertEqual(comment["id"], 99)
        self.assertEqual(comment["issue_number"], 7)
        self.assertEqual(captured[1][1], "/repos/demo-org/demo-repo/issues/7/comments")

    async def test_requires_token(self) -> None:
        gh = _load_module("gh_notok_test", "mcp_servers/github_server/server.py")
        gh.GITHUB_TOKEN = ""
        self.assertIn("error", await gh.github_create_issue("Title"))
        self.assertIn("error", await gh.github_comment_issue(1, "Body"))


class TestJiraWriteTools(unittest.IsolatedAsyncioTestCase):
    async def test_create_issue_and_add_comment_with_adf(self) -> None:
        jr = _load_module("jr_write_test", "mcp_servers/jira_server/server.py")
        jr.JIRA_BASE_URL = "https://example.atlassian.net"
        jr.JIRA_PROJECT = "KAN"
        captured: list[tuple[str, str, dict | None]] = []

        async def mock_request(method, path, params=None, json_body=None):
            captured.append((method, path, json_body))
            if path.endswith("/comment"):
                return {"id": "1001", "created": "2026-12-28T00:00:00Z"}
            return {"id": "555", "key": "KAN-42"}

        jr._request = mock_request

        # Validation checks
        self.assertIn("error", await jr.jira_create_issue("   "))
        self.assertIn("error", await jr.jira_add_comment("", "hello"))
        self.assertIn("error", await jr.jira_add_comment("KAN-1", "   "))

        created = await jr.jira_create_issue("Fix login", "Line 1\nLine 2", issuetype="Bug")
        self.assertEqual(created["key"], "KAN-42")
        self.assertEqual(created["project"], "KAN")
        self.assertEqual(created["url"], "https://example.atlassian.net/browse/KAN-42")
        sent_fields = captured[0][2]["fields"]
        self.assertEqual(sent_fields["project"], {"key": "KAN"})
        self.assertEqual(sent_fields["issuetype"], {"name": "Bug"})
        self.assertEqual(sent_fields["description"]["type"], "doc")
        self.assertEqual(len(sent_fields["description"]["content"]), 2)

        comment = await jr.jira_add_comment("KAN-42", "Patch verified")
        self.assertEqual(comment["id"], "1001")
        self.assertEqual(comment["issue_key"], "KAN-42")
        self.assertEqual(captured[1][1], "/rest/api/3/issue/KAN-42/comment")
        self.assertEqual(captured[1][2]["body"]["type"], "doc")

    async def test_get_project_defaults_to_env(self) -> None:
        jr = _load_module("jr_proj_test", "mcp_servers/jira_server/server.py")
        jr.JIRA_BASE_URL = "https://example.atlassian.net"
        jr.JIRA_PROJECT = "KAN"

        async def mock_request(method, path, params=None, json_body=None):
            return {"key": "KAN", "name": "My Kanban", "projectTypeKey": "software"}

        jr._request = mock_request
        proj = await jr.jira_get_project()
        self.assertEqual(proj["key"], "KAN")


if __name__ == "__main__":
    unittest.main()
