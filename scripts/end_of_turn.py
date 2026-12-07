"""End-of-turn check: before Claude hands back, run the configured checks on the files it touched.

For each zone of `checks` (`paths` globs, optional `root`), the files this session wrote (Edit,
Write and the like, in its transcript and its subagents') that are still modified or untracked are
matched; nothing runs when the session wrote nothing in the repository, so a shared checkout never
makes one session fix another's work. Files changed only through the shell are not seen. the commands named in `onStop` (default: lint, types) run from the zone
root, with `{files}` replaced by those files relative to it. A failure blocks the stop once,
with the output, so the problem is fixed before you see the turn.

Not every failure blocks:
- a zone's `preflight` command fails (the environment does not serve this checkout): its checks are
  skipped with a warning;
- the output reads like a broken environment rather than code (a container not running, a variable
  missing, a command not found): a warning;
- the same failures as the last block, unchanged: a warning, once blocked is enough.

Quiet while a quorum role is still running (its work is not finished), or when Claude is already
continuing because of this hook (no loop). Advisory, never blocking, until a developer role
(backend, frontend) has returned its report after the tester in phase dev: red tests and the
missing classes they name are expected there.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import re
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


EDIT_TOOLS = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}


def session_files(transcript: Path, repo: Path) -> set[str] | None:
    """Repository paths written by the session and its subagents; None when there is no transcript."""
    if not transcript.is_file():
        return None
    sources = [transcript, *sorted((transcript.with_suffix("") / "subagents").glob("*.jsonl"))]
    root = repo.resolve()
    written: set[str] = set()
    for source in sources:
        for line in source.read_text(errors="replace").splitlines():
            if '"tool_use"' not in line:
                continue
            try:
                content = (json.loads(line).get("message") or {}).get("content") or []
            except json.JSONDecodeError:
                continue
            for block in content if isinstance(content, list) else []:
                key = EDIT_TOOLS.get(block.get("name")) if isinstance(block, dict) and block.get("type") == "tool_use" else None
                path = (block.get("input") or {}).get(key) if key else None
                if not path:
                    continue
                try:
                    written.add(str(Path(path).resolve().relative_to(root)))
                except ValueError:
                    pass   # outside the repository
    return written


ENVIRONMENT = re.compile(
    r'service "[^"]+" is not running|required variable \S+ is missing|no such service|No such container'
    r"|Cannot connect to the Docker daemon|is the docker daemon running|container \S+ is not running"
    r"|command not found|No such file or directory: '?(?:docker|make|npm|pnpm|composer)",
    re.IGNORECASE)


def environment_failure(output: str, returncode: int) -> bool:
    """True when the failure says the environment is broken, not the code."""
    return returncode in (126, 127) or bool(ENVIRONMENT.search(output))


def fingerprint(failures: list[str]) -> str:
    """Same failures, same print: numbers (durations, counts, ports) are left out."""
    return hashlib.sha256(re.sub(r"\d+", "#", "\n".join(sorted(failures))).encode()).hexdigest()[:16]


def plan(checks: dict, files: list[str]) -> list[tuple[str, str, str, list[str]]]:
    """(zone, check name, command, files relative to the zone root) for every check to run."""
    runs = []
    for zone, settings in (checks or {}).items():
        mine = [f for f in files if any(fnmatch.fnmatch(f, pattern) for pattern in settings.get("paths", []))]
        if not mine:
            continue
        root = settings.get("root", "").strip("/")
        relative = [f[len(root) + 1:] if root and f.startswith(root + "/") else f for f in mine]
        preflight = settings.get("preflight")
        if preflight:
            runs.append((zone, "preflight", preflight, relative))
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


def run(repo: Path, runs: list[tuple[str, str, str, list[str]]], checks: dict) -> tuple[list[str], list[str]]:
    """(code failures, environment warnings). A failed preflight skips the rest of its zone."""
    failures: list[str] = []
    warnings: list[str] = []
    skipped: set[str] = set()
    for zone, name, command, files in runs:
        if zone in skipped:
            continue
        root = repo / checks[zone].get("root", "")
        line = command.replace("{files}", " ".join(shlex.quote(f) for f in files)) if "{files}" in command else command
        try:
            result = subprocess.run(line, shell=True, cwd=root, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            failures.append(f"[{zone}.{name}] timed out after 600 s: {line}")
            continue
        if result.returncode == 0:
            continue
        output = (result.stdout + result.stderr).strip()[-OUTPUT_LIMIT:]
        if name == "preflight":
            skipped.add(zone)
            warnings.append(f"[{zone}] checks skipped, preflight `{line}` failed (the environment does not serve "
                            f"this checkout):\n{output}")
        elif environment_failure(output, result.returncode):
            warnings.append(f"[{zone}.{name}] environment, not code: `{line}`:\n{output}")
        else:
            failures.append(f"[{zone}.{name}] `{line}` failed:\n{output}")
    return failures, warnings
