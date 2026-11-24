#!/usr/bin/env python3
"""Check the paths a project's guides cite against a revision of its repository.

  scripts/verify_knowledge.py [--ref REF] [--fetch] [--cwd DIR] [guide.md ...]

Without guides: every `.md` under the configuration's `knowledge.guides`, `knowledge.rules` and
`knowledge.decisions`. Each path between backticks must exist in the revision (as written, under one
of `knowledge.verify.prefixes`, or as the end of a single path), or in the knowledge folders
themselves (directly, or through `knowledge.verify.aliases`), and each `file:line` must fit in its
file. Output: one block per guide, with the guide's line and the faulty path; exit 1 on a problem.
Read-only (except `git fetch` with --fetch).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

EXT = r"(?:php|py|rb|go|rs|java|kt|cs|ts|tsx|js|jsx|mjs|vue|svelte|tpl|twig|yaml|yml|json|toml|md|sh|xml|scss|css|sql|neon|dist|env|conf|html)"
PATH_RE = re.compile(r"(?<![\w/~$.-])((?:[\w@.-]+/)*[\w@.-]+\." + EXT + r")((?::\d+(?:-\d+)?)(?:,\d+(?:-\d+)?)*)?(?![\w])")
SKIP = ("*", "{", "<", "…", "$", "~", "http", "%", "...")
ALWAYS_IGNORED = r"^(?:vendor/|node_modules/|var/)"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def default_ref(repo: Path) -> str:
    head = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
                          capture_output=True, text=True).stdout.strip()
    return head or "HEAD"


class Checker:
    def __init__(self, repo: Path, ref: str, roots: list[Path], verify: dict):
        self.repo, self.ref, self.roots = repo, ref, roots
        self.files = set(git(repo, "ls-tree", "-r", "--name-only", ref).splitlines())
        self.by_suffix: dict[str, list[str]] = {}
        for f in self.files:
            parts = f.split("/")
            for i in range(len(parts)):
                self.by_suffix.setdefault("/".join(parts[i:]), []).append(f)
        self.prefixes = [""] + [p.rstrip("/") + "/" for p in verify.get("prefixes", []) if p]
        self.aliases = {k: Path(v).expanduser() for k, v in (verify.get("aliases") or {}).items()}
        self.ignore = re.compile("|".join([ALWAYS_IGNORED, *verify.get("ignore", [])]))
        self.lines: dict[str, int] = {}
        # Knowledge files by every suffix of their path: a guide may cite `modules/x.md` from anywhere.
        self.known: set[str] = set()
        for root in roots:
            if root.is_file():
                self.known.add(root.name)
            elif root.is_dir():
                for f in root.rglob("*"):
                    parts = f.relative_to(root).parts
                    self.known.update("/".join(parts[i:]) for i in range(len(parts)))

    def line_count(self, path: str) -> int:
        if path not in self.lines:
            self.lines[path] = git(self.repo, "show", f"{self.ref}:{path}").count("\n") + 1
        return self.lines[path]

    def resolve(self, path: str, guide: Path) -> tuple[str, str | None] | None:
        for alias, target in self.aliases.items():
            if path.startswith(alias):
                return ("knowledge", None) if (target / path[len(alias):]).exists() else None
        if (guide.parent / path).exists() or path in self.known:
            return ("knowledge", None)
        for prefix in self.prefixes:
            if prefix + path in self.files:
                return ("repo", prefix + path)
        hits = self.by_suffix.get(path)
        if hits and ("/" in path or len(hits) == 1):
            return ("repo", hits[0])
        return ("ambiguous", None) if hits else None

    def check(self, guide: Path) -> tuple[int, list[str]]:
        checked, problems = 0, []
        for number, line in enumerate(guide.read_text(errors="ignore").splitlines(), 1):
            for span in re.findall(r"`([^`]+)`", line):
                if "://" in span or re.search(r"\.\w+\.(test|local|example|com|org|net|fr|dev)\b", span):
                    continue  # a URL, not a path of the repository
                for m in PATH_RE.finditer(span):
                    path, where = m.group(1), m.group(2)
                    around = span[max(0, m.start() - 1):m.end() + 1]
                    if any(s in around for s in SKIP) or path.startswith(("./", "../")):
                        continue
                    if "/" not in path and not where:
                        continue  # a bare file name is too ambiguous to judge
                    checked += 1
                    if self.ignore.search(path):
                        continue
                    found = self.resolve(path, guide)
                    if found is None:
                        problems.append(f"  l.{number}: not found  {path}")
                    elif found[0] == "repo" and where:
                        highest = max(int(x) for x in re.findall(r"\d+", where))
                        count = self.line_count(found[1])
                        if highest > count:
                            problems.append(f"  l.{number}: line {highest} > {count} lines  {path}{where}")
        return checked, problems


def main(argv: list[str]) -> int:
    from quorum_config import ConfigError, load
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--ref"); parser.add_argument("--fetch", action="store_true"); parser.add_argument("--cwd", default=".")
    parser.add_argument("guides", nargs="*")
    args = parser.parse_args(argv)
    try:
        config = load(Path(args.cwd))
    except ConfigError as error:
        print(error)
        return 2
    repo = Path(git(Path(args.cwd), "rev-parse", "--show-toplevel").strip())
    if args.fetch:
        subprocess.run(["git", "-C", str(repo), "fetch", "-q", "origin"], check=True)
    verify = config.get("knowledge.verify", {}) or {}
    ref = args.ref or verify.get("ref") or default_ref(repo)

    def folder(p: str) -> Path:
        path = Path(p).expanduser()
        return path if path.is_absolute() else repo / path
    roots = [folder(p) for kind in ("guides", "rules", "decisions") for p in (config.get(f"knowledge.{kind}", []) or [])]
    guides = [Path(g) for g in args.guides] or sorted(
        {p for root in roots for p in ([root] if root.is_file() else root.rglob("*.md") if root.is_dir() else [])})
    checker = Checker(repo, ref, roots, verify)
    total = bad = 0
    for guide in guides:
        checked, problems = checker.check(guide)
        total += checked
        if problems:
            bad += len(problems)
            print(guide)
            print("\n".join(problems))
    sha = git(repo, "rev-parse", "--short", ref).strip()
    print(f"\n{total} paths checked against {ref} ({sha}), {bad} problem(s).")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
