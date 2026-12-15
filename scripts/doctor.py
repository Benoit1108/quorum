#!/usr/bin/env python3
"""Check a quorum installation for the current directory and say exactly what to fix.

  scripts/doctor.py [--cwd DIR]

Changes nothing. One line per check, `ok`, `warn` or `fail`, each failure with the thing to do;
it keeps going after a failure so the whole picture comes in one pass. Exit 1 on any failure.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class Report:
    def __init__(self):
        self.failed = False

    def line(self, level: str, text: str, fix: str = "") -> None:
        mark = {"ok": "✓", "warn": "!", "fail": "✗"}[level]
        print(f"{mark} {text}" + (f"\n    → {fix}" if fix else ""))
        self.failed |= level == "fail"


def check(cwd: Path, report: Report) -> None:
    try:
        import pylib  # noqa: F401,E402 — quorum's private library folder on sys.path
        import yaml  # noqa: F401
        import jsonschema  # noqa: F401
        report.line("ok", "Python dependencies: PyYAML, jsonschema")
    except ImportError as error:
        report.line("fail", f"Python dependency missing: {error.name}", "start a Claude Code session: quorum installs them in ~/.local/share/quorum/pylib; or pip install --user pyyaml jsonschema")
        return

    from quorum_config import ConfigError, find, load
    path = find(cwd)
    if path is None:
        report.line("fail", f"no configuration for {cwd}",
                    "create .quorum/config.yaml, or map this directory in ~/.config/quorum/projects.yaml "
                    "(from config.example.yaml), or set QUORUM_CONFIG")
        return
    try:
        config = load(cwd)
    except ConfigError as error:
        report.line("fail", str(error))
        return
    report.line("ok", f"configuration: {path} (project {config.name})")
    top = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    repo = Path(top) if top else cwd  # knowledge and check roots are relative to the repository

    result = subprocess.run([sys.executable, str(HERE / "validate-config.py"), str(path)], capture_output=True, text=True)
    if result.returncode == 0:
        report.line("ok", "configuration matches the schema")
    else:
        report.line("fail", "configuration does not match the schema", result.stdout.strip().replace("\n", "\n      "))

    archive = config.archive
    parent = archive if archive.exists() else archive.parent
    if os.access(parent if parent.exists() else Path.home(), os.W_OK):
        report.line("ok", f"archive: {archive}")
    else:
        report.line("fail", f"archive not writable: {archive}", "fix the permissions or set `archive` elsewhere")

    forge = config.get("forge", {})
    tool = {"gitlab": "glab", "github": "gh"}.get(forge.get("kind"))
    if tool and shutil.which(tool):
        env = {**os.environ, "GITLAB_HOST": forge["host"]} if forge.get("kind") == "gitlab" and forge.get("host") else None
        auth = subprocess.run([tool, "auth", "status"], capture_output=True, text=True, env=env, timeout=20)
        if auth.returncode == 0:
            report.line("ok", f"forge: {forge['kind']} through {tool}, authenticated")
        else:
            report.line("fail", f"forge: {tool} is not authenticated", f"{tool} auth login")
    elif tool:
        report.line("fail", f"forge: {tool} not found", f"install {tool}")
    import forge as forge_adapter
    branches = forge_adapter.protected_branches(config.data, archive / "cache")
    cache_file = archive / "cache" / "protected-branches.json"
    answered = isinstance(forge.get("protectedBranches"), list) or cache_file.is_file()
    level = "ok" if answered else "warn"
    report.line(level, f"protected branches: {', '.join(branches) or 'none (commits on the default branch are allowed)'}",
                "" if answered else "the forge API did not answer: the guard falls back to main and master")

    if config.get("tracker.kind") == "jira":
        report.line("warn", "tracker: Jira goes through your session's Atlassian connector; it cannot be checked from here",
                    "check that the Atlassian tools are listed in a session (/mcp)")

    for zone, settings in (config.get("checks") or {}).items():
        root = repo / settings["root"] if settings.get("root") else repo
        if not root.is_dir():
            report.line("fail", f"checks.{zone}.root: {settings.get('root')}", f"{root} does not exist: fix the zone's root")
            continue
        for name in ("test", "integration", "lint", "format", "types"):
            command = settings.get(name)
            if not command:
                continue
            first = command.split()[0]
            found = shutil.which(first) or (root / first).exists() or first in ("make", "cd", "docker")
            report.line("ok" if found else "warn", f"checks.{zone}.{name}: {command}",
                        "" if found else f"`{first}` not found from {root}")
        if settings.get("preflight"):
            try:
                result = subprocess.run(settings["preflight"], shell=True, cwd=root, capture_output=True, text=True, timeout=60)
                passed, detail = result.returncode == 0, (result.stdout + result.stderr).strip()[-300:]
            except subprocess.TimeoutExpired:
                passed, detail = False, "timed out after 60 s"
            except OSError as error:
                passed, detail = False, str(error)
            report.line("ok" if passed else "warn", f"checks.{zone}.preflight: {settings['preflight']}",
                        "" if passed else f"the environment does not serve this checkout; end-of-turn checks of {zone} "
                        f"will be skipped: {detail}")

    for kind in ("guides", "rules", "decisions"):
        for folder in config.get(f"knowledge.{kind}", []) or []:
            target = Path(folder).expanduser() if Path(folder).expanduser().is_absolute() else repo / folder
            report.line("ok" if target.exists() else "fail", f"knowledge.{kind}: {folder}",
                        "" if target.exists() else "the folder does not exist")
    if config.get("knowledge.rules"):
        import rules_sync
        _, sources, target = rules_sync.resolve(cwd)
        copies, removals = rules_sync.plan(sources, target)
        stale = len(copies) + len(removals)
        report.line("ok" if not stale else "warn", f"rules in {target}: " + ("in sync" if not stale else f"{stale} to sync"),
                    "" if not stale else "a new session syncs them, or run scripts/rules_sync.py")
        ignored = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", str(target / "x.md")]).returncode == 0
        report.line("ok" if ignored else "fail", "rules target ignored by git" if ignored else f"{target} is not ignored by git",
                    "" if ignored else "add it to the repository's .gitignore (or .git/info/exclude)")
    if config.get("addenda"):
        folder = Path(config.get("addenda")).expanduser()
        target = folder if folder.is_absolute() else path.parent / folder
        report.line("ok" if target.is_dir() else "fail", f"addenda: {target}", "" if target.is_dir() else "create it, one <role>.md per role")

    notify = config.get("notify", {}) or {}
    if notify.get("desktop", True):
        report.line("ok" if shutil.which("notify-send") else "warn", "desktop notifications",
                    "" if shutil.which("notify-send") else "notify-send not found: install libnotify")
    topic = (notify.get("ntfy") or {}).get("topicFile")
    if topic:
        topic_path = Path(topic).expanduser()
        if not topic_path.is_file():
            report.line("fail", f"ntfy topic file missing: {topic_path}", "write the topic in it, chmod 600")
        elif stat.S_IMODE(topic_path.stat().st_mode) & 0o077:
            report.line("warn", f"ntfy topic file is readable by others: {topic_path}", f"chmod 600 {topic_path}")
        else:
            report.line("ok", "ntfy topic file")

    epics(repo, cwd, report, config.get("workflow.ticketSessions", "worktree") or "worktree", config.get("forge.kind") or "")

    if archive.is_dir():
        from archive import Archive
        problems = Archive(archive).validate()
        report.line("ok" if not problems else "fail", f"archive content: {len(Archive(archive).keys())} subject(s)",
                    "; ".join(problems[:3]))


BACKGROUND_RULE = "Bash(claude --bg:*)"


SHIP_RULES = {"github": ("Bash(git push:*)", "Bash(gh pr create:*)"), "gitlab": ("Bash(git push:*)", "Bash(glab mr create:*)")}


def covered(rule: str, allow: list[str]) -> bool:
    """True when an allow rule grants `rule` (same rule, or a wider prefix such as Bash(git:*))."""
    inner = rule[len("Bash("):-len(":*)")]
    for granted in allow:
        if granted == "Bash" or granted == rule:
            return True
        if granted.startswith("Bash(") and granted.endswith(":*)") and inner.startswith(granted[len("Bash("):-len(":*)")]):
            return True
    return False


def epics(repo: Path, cwd: Path, report: Report, sessions: str = "worktree", forge: str = "") -> None:
    """An epic runs each ticket in a background session: the project must be trusted (a background
    session cannot show the trust prompt) and the lead allowed to start one (auto mode refuses it)."""
    home = Path(os.environ.get("HOME", "~")).expanduser()
    try:
        projects = json.loads((home / ".claude.json").read_text()).get("projects", {})
    except (OSError, json.JSONDecodeError):
        projects = {}
    trusted = any(projects.get(str(p), {}).get("hasTrustDialogAccepted") for p in (cwd, repo, *cwd.parents))
    report.line("ok" if trusted else "warn", "epics: project trusted for background sessions" if trusted
                else "epics: this project was never trusted in an interactive session",
                "" if trusted else f"run `claude` once in {repo} and accept the trust prompt")
    allow: list[str] = []
    for settings in (home / ".claude" / "settings.json", repo / ".claude" / "settings.json",
                     repo / ".claude" / "settings.local.json"):
        try:
            allow += json.loads(settings.read_text()).get("permissions", {}).get("allow", []) or []
        except (OSError, json.JSONDecodeError, AttributeError):
            pass
    allowed = BACKGROUND_RULE in allow
    report.line("ok" if allowed else "warn", "epics: the lead may start ticket sessions" if allowed
                else "epics: starting a ticket session is not allowed",
                "" if allowed else f'add "{BACKGROUND_RULE}" to permissions.allow in ~/.claude/settings.json')
    missing = [rule for rule in SHIP_RULES.get(forge, ()) if not covered(rule, allow)]
    report.line("ok" if not missing else "warn", "epics: ticket sessions may push and open their merge request" if not missing
                else "epics: a ticket session may stop on a permission prompt when it pushes or opens its merge request",
                "" if not missing else "nobody sees a background session's prompt; add " + ", ".join(f'"{r}"' for r in missing)
                + f" to permissions.allow in {repo}/.claude/settings.local.json (the push itself still waits for checkpoint 2)")
    if sessions == "worktree":
        ignored = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", ".claude/worktrees/x"],
                                 capture_output=True).returncode == 0
        report.line("ok" if ignored else "warn", "epics: ticket worktrees (.claude/worktrees/) are ignored by git" if ignored
                    else "epics: each ticket session makes a worktree under .claude/worktrees/, which git would show as untracked",
                    "" if ignored else f"echo '.claude/worktrees/' >> {repo}/.git/info/exclude")
    if sessions == "checkout":
        isolation = None
        for settings in (repo / ".claude" / "settings.local.json", repo / ".claude" / "settings.json"):
            try:
                isolation = isolation or (json.loads(settings.read_text()).get("worktree") or {}).get("bgIsolation")
            except (OSError, json.JSONDecodeError):
                pass
        report.line("ok" if isolation == "none" else "fail",
                    "epics: ticket sessions may write in the main checkout" if isolation == "none"
                    else "epics: ticket sessions work in the main checkout, which Claude Code refuses to background sessions",
                    "" if isolation == "none" else
                    f'add "worktree": {{"bgIsolation": "none"}} to {repo}/.claude/settings.local.json, or set workflow.ticketSessions: worktree')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cwd", default=".")
    args = parser.parse_args()
    report = Report()
    check(Path(args.cwd).resolve(), report)
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
