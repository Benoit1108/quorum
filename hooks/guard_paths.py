#!/usr/bin/env python3
"""PreToolUse hook on Edit, Write, MultiEdit and NotebookEdit: refuse what a quorum role may not
write (scripts/guard.py, evaluate_write): check configurations and baselines, the tester's tests.

Silent outside a configured project and for anyone but a quorum role. Never blocks on its own
failure: a broken guard reports on stderr and lets the write through.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def main() -> int:
    payload = json.load(sys.stdin)
    agent_type = payload.get("agent_type") or ""
    if not agent_type:
        return 0  # the lead or the user
    tool_input = payload.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    cwd = Path(payload.get("cwd") or ".")
    try:
        import guard
        import journal
        from quorum_config import ConfigError, load
        try:
            config = load(cwd)
        except ConfigError:
            return 0
        role = journal.role_of(agent_type, config.get("aliases", {}) or {})
        if not role or not target:
            return 0
        path = Path(target) if Path(target).is_absolute() else cwd / target
        top = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=5).stdout.strip()
        try:
            relative = path.resolve().relative_to(Path(top).resolve()).as_posix() if top else path.as_posix()
        except ValueError:
            return 0  # outside the repository: not this guard's business
        reason = guard.evaluate_write(relative, path.exists(), role,
                                      config.get("guards.protectedPaths"), config.get("guards.testPaths"))
    except Exception as error:  # noqa: BLE001 — a guard bug must not block the session
        print(f"quorum guard_paths: {error}", file=sys.stderr)
        return 0
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": f"Blocked by quorum: {reason}"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
