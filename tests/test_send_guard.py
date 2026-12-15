import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import send_guard as G  # noqa: E402


class SendGuardTest(unittest.TestCase):
    def test_tracker_writes_ask(self):
        for tool in ("mcp__claude_ai_Atlassian_MCP__addOrEditJiraIssueComment",
                     "mcp__claude_ai_Atlassian_MCP__transitionJiraIssue",
                     "mcp__claude_ai_Atlassian_MCP__executeWrite",
                     "mcp__claude_ai_Atlassian_Rovo__createJiraIssue",
                     "mcp__claude_ai_Linear__save_issue",
                     "mcp__github__create_issue", "mcp__github__add_issue_comment"):
            self.assertEqual(G.decision(tool, G.DEFAULT), "ask", tool)

    def test_reads_and_other_tools_pass(self):
        for tool in ("mcp__claude_ai_Atlassian_MCP__getJiraIssue",
                     "mcp__claude_ai_Atlassian_MCP__searchJiraIssuesUsingJql",
                     "mcp__claude_ai_Atlassian_MCP__executeRead",
                     "mcp__claude_ai_Atlassian_Rovo__getTransitionsForJiraIssue",
                     "mcp__github__get_issue", "mcp__easel__chart"):
            self.assertIsNone(G.decision(tool, G.DEFAULT), tool)

    def test_empty_list_turns_it_off(self):
        self.assertIsNone(G.decision("mcp__claude_ai_Atlassian_MCP__transitionJiraIssue", []))


if __name__ == "__main__":
    unittest.main()
