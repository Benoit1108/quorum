#!/usr/bin/env python3
"""Keep the pack's path-scoped rules installed in the repository, as real copies.

  scripts/rules_sync.py [--cwd DIR] [--check]

Claude Code does not load a rule with `paths:` through a symbolic link, so rules are copied into
`<repo>/<knowledge.rulesTarget>` (default `.claude/rules/quorum`). A copy that differs from its source
is replaced, a copy whose source is gone is removed — only files this script installed (listed in
`.quorum-managed` there) are ever removed. The SessionStart hook runs it, so a changed rule never stays
stale. Make sure the target is ignored by the repository's git (the doctor checks it).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
MANIFEST = ".quorum-managed"


def plan(sources: list[Path], target: Path) -> tuple[dict[Path, Path], list[Path]]:
    """(target file → source file to copy because it differs or is missing, managed files to remove)."""
    wanted = {target / src.name: src for folder in sources if folder.is_dir() for src in sorted(folder.glob("*.md"))}
    copies = {dst: src for dst, src in wanted.items() if not dst.is_file() or dst.read_bytes() != src.read_bytes()}
    managed = (target / MANIFEST).read_text().split() if (target / MANIFEST).is_file() else []
    removals = [target / name for name in managed if target / name not in wanted and (target / name).is_file()]
    return copies, removals


def apply(sources: list[Path], target: Path) -> tuple[int, int]:
    copies, removals = plan(sources, target)
    target.mkdir(parents=True, exist_ok=True)
    for dst, src in copies.items():
        shutil.copyfile(src, dst)
    for path in removals:
        path.unlink()
    names = sorted({src.name for folder in sources if folder.is_dir() for src in folder.glob("*.md")})
    (target / MANIFEST).write_text("\n".join(names) + "\n")
    return len(copies), len(removals)


def resolve(cwd: Path):
    from quorum_config import load
    config = load(cwd)
    repo = Path(subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() or cwd)
    sources = [Path(p).expanduser() if Path(p).expanduser().is_absolute() else repo / p for p in (config.get("knowledge.rules", []) or [])]
    return repo, sources, repo / (config.get("knowledge.rulesTarget") or ".claude/rules/quorum")


def main(argv: list[str]) -> int:
    from quorum_config import ConfigError
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cwd", default="."); parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        _, sources, target = resolve(Path(args.cwd))
    except ConfigError as error:
        print(error)
        return 2
    if args.check:
        copies, removals = plan(sources, target)
        for dst in copies:
            print(f"stale or missing: {dst}")
        for path in removals:
            print(f"orphan: {path}")
        return 1 if copies or removals else 0
    copied, removed = apply(sources, target)
    print(f"rules: {copied} copied, {removed} removed, into {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
