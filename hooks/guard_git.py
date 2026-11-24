#!/usr/bin/env python3
"""PreToolUse hook on Bash: refuse what the git guard forbids (scripts/guard.py).

Silent outside a project quorum has a configuration for. Never blocks on its own failure: a
broken guard must not stop the session, it reports on stderr and lets the command through.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def git(cwd: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def main() -> int:
    payload = json.load(sys.stdin)
    command = (payload.get("tool_input") or {}).get("command", "")
    cwd = Path(payload.get("cwd") or ".")
    try:
        import forge
        import guard
        from quorum_config import ConfigError, load
        try:
            config = load(cwd)
        except ConfigError:
            return 0
        git_dir = git(cwd, "rev-parse", "--absolute-git-dir")
        ctx = guard.Context(
            branch=git(cwd, "branch", "--show-current"),
            protected=forge.protected_branches(config.data, config.archive / "cache"),
            rebase_in_progress=bool(git_dir) and any((Path(git_dir) / d).is_dir() for d in ("rebase-merge", "rebase-apply")),
            agent_type=payload.get("agent_type") or "",
            is_role=(payload.get("agent_type") or "") in (config.get("aliases", {}) or {}),
            forbid=config.get("guards.forbid", []) or [],
            forbid_attribution=config.get("commit.forbidAttribution", True),
            cwd=cwd,
        )
        reason = guard.evaluate(command, ctx)
    except Exception as error:  # noqa: BLE001 — a guard bug must not block the session
        print(f"quorum guard_git: {error}", file=sys.stderr)
        return 0
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": f"Blocked by quorum: {reason}"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
