#!/usr/bin/env python3
"""PreToolUse hook on MCP tools: anything that writes to the tracker asks the user first.

A comment, a transition, a new ticket or an edited description is visible to the whole team at once,
and auto mode would let it through. quorum's rule is "sent outside on agreement" (commands/quorum.md,
Guardrails); this makes the agreement a real prompt instead of a promise. In a project quorum has a
configuration for, a tool whose name matches `guards.askTools` (regular expressions, case
insensitive; the default covers Jira/Atlassian, Linear and GitHub issue writes) gets an "ask"
decision: the user sees the call and answers it. `guards.askTools: []` turns it off. Silent elsewhere,
and never blocks on its own failure.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

DEFAULT = [
    r"^mcp__.*(atlassian|jira|confluence).*__(add|create|edit|update|transition|delete|execute(write|destructive))",
    r"^mcp__.*linear.*__(create|update|save|delete)",
    r"^mcp__.*github.*__(create|update|add)_?(issue|comment|sub_issue)",
]
REASON = ("quorum: this call writes to the tracker, which the whole team sees. It needs your go: "
          "accept only if you agreed to this exact content.")


def decision(tool: str, patterns: list[str]) -> str | None:
    return "ask" if any(re.search(p, tool, re.IGNORECASE) for p in patterns) else None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        from quorum_config import ConfigError, load
        try:
            config = load(Path(payload.get("cwd") or "."))
        except ConfigError:
            return 0
        patterns = config.get("guards.askTools")
        if patterns is None:
            patterns = DEFAULT
        verdict = decision(payload.get("tool_name") or "", patterns)
    except Exception as error:  # noqa: BLE001 — a guard bug must not block the session
        print(f"quorum send_guard: {error}", file=sys.stderr)
        return 0
    if verdict:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": verdict,
                                                 "permissionDecisionReason": REASON}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
