"""End-of-turn check: before Claude hands back, run the configured checks on the files it touched.

For each zone of `checks` (`paths` globs, optional `root`), the files modified since HEAD or
untracked are matched; the commands named in `onStop` (default: lint, types) run from the zone
root, with `{files}` replaced by those files relative to it. A failure blocks the stop once,
with the output, so the problem is fixed before you see the turn.

Quiet when: a quorum role is still running (its work is not finished), the last role to finish is
the tester and nobody started since (tests are red on purpose), or Claude is already continuing
because of this hook (no loop).
"""
from __future__ import annotations

import fnmatch
import shlex
import subprocess
from pathlib import Path

OUTPUT_LIMIT = 3000


def touched_files(repo: Path) -> list[str]:
    def lines(*args: str) -> list[str]:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=20)
        return [line for line in result.stdout.splitlines() if line]
    return sorted(set(lines("diff", "--name-only", "HEAD")) | set(lines("ls-files", "--others", "--exclude-standard")))


def plan(checks: dict, files: list[str]) -> list[tuple[str, str, str, list[str]]]:
    """(zone, check name, command, files relative to the zone root) for every check to run."""
    runs = []
    for zone, settings in (checks or {}).items():
        mine = [f for f in files if any(fnmatch.fnmatch(f, pattern) for pattern in settings.get("paths", []))]
        if not mine:
            continue
        root = settings.get("root", "").strip("/")
        relative = [f[len(root) + 1:] if root and f.startswith(root + "/") else f for f in mine]
        for name in settings.get("onStop", ["lint", "types"]):
            command = settings.get(name)
            if command:
                runs.append((zone, name, command, relative))
    return runs


def quiet(events: list[dict]) -> bool:
    open_ids: dict[str, bool] = {}
    last_done_role = None
    started_after = False
    for event in events:
        if not event.get("agent_id"):
            continue
        is_start = event.get("state") == "start"
        open_ids[event["agent_id"]] = is_start
        if is_start:
            started_after = True
        elif event.get("state") == "done":
            last_done_role, started_after = event.get("who"), False
    if any(open_ids.values()):
        return True
    return last_done_role == "tester" and not started_after


def run(repo: Path, runs: list[tuple[str, str, str, list[str]]], checks: dict) -> list[str]:
    failures = []
    for zone, name, command, files in runs:
        root = repo / checks[zone].get("root", "")
        line = command.replace("{files}", " ".join(shlex.quote(f) for f in files)) if "{files}" in command else command
        try:
            result = subprocess.run(line, shell=True, cwd=root, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            failures.append(f"[{zone}.{name}] timed out after 600 s: {line}")
            continue
        if result.returncode != 0:
            output = (result.stdout + result.stderr).strip()[-OUTPUT_LIMIT:]
            failures.append(f"[{zone}.{name}] `{line}` failed:\n{output}")
    return failures
