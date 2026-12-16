"""Git guard: decide whether a shell command must be refused, before Claude Code runs it.

`evaluate()` is pure (everything it needs is passed in) so the rules are tested without a
repository or a network; `hooks/guard_git.py` gathers the context and answers Claude Code.
Rules that are always on in a configured project:
  - no commit on a protected branch (a rebase that replays commits is allowed);
  - no push to or from a protected branch, no force push without --force-with-lease;
  - no `commit --amend` while a rebase is stopped (it would rewrite the replayed commit);
  - no tool attribution in a commit or merge request when `commit.forbidAttribution` (default on);
  - a quorum role never commits, pushes or opens a merge request: the lead does, after your go.
Optional, from `guards.forbid`: `stash-untracked` (git stash -u / --all).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ATTRIBUTION = re.compile(r"co-authored-by:|generated with \[?claude", re.I)
SHIPPING = re.compile(r"\bgit\s.*\b(commit|push)\b|\b(glab\s+mr\s+create|gh\s+pr\s+create)\b")
SEGMENT = re.compile(r"&&|\|\||[;|\n]")   # a push rule reads only the push itself, not a chained command
FILE_OPTION = re.compile(r"(?:^|\s)(?:-F|--file|--description-file|--body-file)[\s=]+([^\s;&|]+)")


@dataclass
class Context:
    branch: str = ""
    protected: list[str] = field(default_factory=lambda: ["main", "master"])
    rebase_in_progress: bool = False
    agent_type: str = ""                     # set when a subagent runs the command
    is_role: bool = False                    # that subagent plays a quorum role (prefix or alias)
    forbid: list[str] = field(default_factory=list)
    forbid_attribution: bool = True
    cwd: Path = Path(".")


def _without_quotes(command: str) -> str:
    """Structure checks ignore quoted text: a commit message that cites `push --force` is fine."""
    command = re.sub(r'"(?:\\.|[^"\\])*"', '""', command, flags=re.S)
    return re.sub(r"'[^']*'", "''", command)


def evaluate(command: str, ctx: Context) -> str | None:
    """Return the refusal reason, or None when the command may run."""
    if "git" not in command and "glab" not in command and "gh " not in command:
        return None
    bare = _without_quotes(command)
    names = "|".join(re.escape(b) for b in ctx.protected) or "(?!)"

    if (ctx.is_role or ctx.agent_type.startswith("quorum:")) and SHIPPING.search(bare):
        return "a quorum role never commits, pushes or opens a merge request: return the plan, the lead runs it after the user's go."

    if ctx.forbid_attribution and re.search(r"\bgit\s.*\bcommit\b|\b(glab\s+mr|gh\s+pr)\b", bare):
        if ATTRIBUTION.search(command):
            return "no tool attribution (Co-Authored-By trailer, \"Generated with\" line): remove it and retry."
        for name in FILE_OPTION.findall(command):
            path = Path(name) if Path(name).is_absolute() else ctx.cwd / name
            if path.is_file() and ATTRIBUTION.search(path.read_text(errors="ignore")):
                return f"{path} carries a tool attribution: remove it and retry."

    if "stash-untracked" in ctx.forbid and re.search(r"\bgit\s.*\bstash\b", bare) \
            and re.search(r"\s(-u|--include-untracked|-a|--all)(\s|$)", bare):
        return "git stash -u / --all is forbidden in this project: use a worktree instead."

    if re.search(r"\bgit\s.*\bcommit\b", bare) and "rebase" not in bare and re.fullmatch(names, ctx.branch or "-"):
        return f"commit on the protected branch '{ctx.branch}': create a feature branch first."

    if re.search(r"\bcommit\b.*--amend", bare) and ctx.rebase_in_progress:
        return "a rebase is stopped: --amend would rewrite the replayed commit. Resolve, git add, then git rebase --continue."

    for push in (s for s in SEGMENT.split(bare) if re.search(r"\bgit\s.*\bpush\b", s)):
        if re.search(rf"[\s:+]({names})(\s|$)", push):
            return f"push to a protected branch ({', '.join(ctx.protected)})."
        if re.fullmatch(names, ctx.branch or "-"):
            return f"push from the protected branch '{ctx.branch}'."
        if re.search(r"\s(--force|-f)(\s|$)", push):
            return "push --force without protection: use --force-with-lease."
    return None


# ── Path guard: what a role may write ─────────────────────────────────────────────────────────────
# A role that weakens a linter or a baseline, or rewrites the tester's tests, is caught today only in
# the lead's diff, after the fact. These rules refuse the write itself. They bind quorum roles only:
# the lead and the user keep every right.

PROTECTED_PATHS = [  # `guards.protectedPaths` replaces this list; [] turns it off
    "**/phpstan*.neon*", "**/*baseline*.neon", "**/*baseline*.xml", "**/.php-cs-fixer*.php", "**/psalm*.xml",
    "**/.eslintrc*", "**/eslint.config.*", "**/.prettierrc*", "**/prettier.config.*", "**/biome.json*",
    "**/.stylelintrc*", "**/stylelint.config.*", "**/ruff.toml", "**/.rubocop*.yml",
]
TEST_PATHS = [  # `guards.testPaths` replaces this list; [] turns it off
    "**/tests/**", "**/test/**", "**/__tests__/**", "**/e2e/**", "**/*.test.*", "**/*.spec.*", "**/*Test.php",
    "**/test_*.py", "**/*_test.go",
]
TEST_OWNER = "tester"


def glob_regex(pattern: str) -> re.Pattern:
    """A glob over `/`-separated relative paths: `**/` any depth (zero included), `*` within a segment."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def matches(path: str, patterns: list[str]) -> bool:
    return any(glob_regex(p).match(path) for p in patterns)


def evaluate_write(path: str, exists: bool, role: str | None, protected: list[str] | None = None,
                   tests: list[str] | None = None) -> str | None:
    """Return the refusal reason for a role writing `path` (relative to the repository), or None."""
    if not role:
        return None
    protected = PROTECTED_PATHS if protected is None else protected
    tests = TEST_PATHS if tests is None else tests
    if matches(path, protected):
        return (f"{path} configures a check (linter, static analysis, formatter, baseline): no role changes it. "
                "Fix the code; if the rule itself is wrong, say so in your report and the lead asks the user.")
    if role != TEST_OWNER and exists and matches(path, tests):
        return (f"{path} is a test the tester owns: you may add a new test file, not change an existing one. "
                "A test that looks wrong goes back in your report as an open question, with its output.")
    return None
