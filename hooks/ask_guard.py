#!/usr/bin/env python3
"""PreToolUse hook on AskUserQuestion: a background session cannot ask anyone.

Nobody watches a background session (`claude --bg`): a question asked there with AskUserQuestion
blocks it until someone attaches, and an epic's lead cannot relay it. In a project quorum has a
configuration for, refuse it and send the session to its question file (commands/quorum.md,
"Ticket session of an epic"). Silent elsewhere, and never blocks on its own failure.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

REASON = ("Blocked by quorum: this is a background session, nobody sees this dialog. Write the question "
          "to <ticket dir>/question.md (question, context, options with their consequence, your "
          "recommendation first), journal `event <KEY> <phase> lead waiting`, print `QUESTION: …` and end "
          "your turn: the epic's lead relays it to the user and sends the answer back.")


def main() -> int:
    if os.environ.get("CLAUDE_CODE_SESSION_KIND") != "bg":
        return 0
    try:
        payload = json.load(sys.stdin)
        from quorum_config import ConfigError, load
        try:
            load(Path(payload.get("cwd") or "."))
        except ConfigError:
            return 0
    except Exception as error:  # noqa: BLE001 — a guard bug must not block the session
        print(f"quorum ask_guard: {error}", file=sys.stderr)
        return 0
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": REASON}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
