"""End-of-turn check: before Claude hands back, run the configured checks on the files it touched.

For each zone of `checks` (`paths` globs, optional `root`), the files modified since HEAD or
untracked are matched; the commands named in `onStop` (default: lint, types) run from the zone
root, with `{files}` replaced by those files relative to it. A failure blocks the stop once,
with the output, so the problem is fixed before you see the turn.

Quiet while a quorum role is still running (its work is not finished), or when Claude is already
continuing because of this hook (no loop). Advisory, never blocking, until a developer role
(backend, frontend) has returned its report after the tester in phase dev: red tests and the
missing classes they name are expected there.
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
    touched = set(lines("diff", "--name-only", "HEAD")) | set(lines("ls-files", "--others", "--exclude-standard"))
    return sorted(f for f in touched if (repo / f).is_file())   # a deleted file has nothing to check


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


DEVELOPERS = ("backend", "frontend")
EARLY_PHASES = ("frame", "refine", "dev")


def mode(events: list[dict]) -> str:
    """`quiet` (a role runs), `advise` (code not written yet: report, never block) or `block`."""
    open_ids: dict[str, bool] = {}
    for event in events:
        if event.get("agent_id"):
            open_ids[event["agent_id"]] = event.get("state") == "start"
    if any(open_ids.values()):
        return "quiet"
    phase = next((e.get("phase") for e in reversed(events) if e.get("phase")), None)
    if phase not in EARLY_PHASES:
        return "block"
    developed = False
    for event in events:
        if event.get("who") == "tester" and event.get("state") == "start":
            developed = False
        elif event.get("who") in DEVELOPERS and event.get("state") == "done":
            developed = True
    tested = any(e.get("who") == "tester" for e in events)
    return "advise" if tested and not developed else "block"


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
