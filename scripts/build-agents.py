#!/usr/bin/env python3
"""Build agents/<role>.md from roles/<role>.md and the shared block roles/_common.md.

  scripts/build-agents.py           write agents/
  scripts/build-agents.py --check   exit 1 when agents/ is not what the sources give (CI)

The `verdicts` key of a role's front matter is not a Claude Code key: it is moved into the body,
as the list of verdicts the role may end its report with.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROLES, AGENTS = ROOT / "roles", ROOT / "agents"


def build(source: Path, common: str) -> str:
    text = source.read_text()
    if not text.startswith("---\n"):
        raise SystemExit(f"{source}: no front matter")
    head, body = text[4:].split("\n---\n", 1)
    lines, verdicts = [], []
    for line in head.splitlines():
        if line.startswith("verdicts:"):
            verdicts = [v.strip() for v in line.split(":", 1)[1].split(",") if v.strip()]
        else:
            lines.append(line)
    if not verdicts:
        raise SystemExit(f"{source}: no `verdicts:` in the front matter")
    allowed = ", ".join(f"`{v}`" for v in verdicts)
    return ("---\n" + "\n".join(lines) + "\n---\n"
            f"<!-- Generated from roles/{source.name} by scripts/build-agents.py: edit the source. -->\n"
            + body.rstrip() + "\n\n" + common.rstrip() + f"\n\nVerdicts allowed for your role: {allowed}.\n")


def main(check: bool) -> int:
    common = (ROLES / "_common.md").read_text()
    expected = {AGENTS / s.name: build(s, common) for s in sorted(ROLES.glob("*.md")) if not s.name.startswith("_")}
    stale = [p for p, content in expected.items() if not p.is_file() or p.read_text() != content]
    extra = [p for p in AGENTS.glob("*.md") if p not in expected] if AGENTS.is_dir() else []
    if check:
        for path in stale + extra:
            print(f"out of date: {path.relative_to(ROOT)} (run scripts/build-agents.py)")
        return 1 if stale or extra else 0
    AGENTS.mkdir(exist_ok=True)
    for path in stale:
        path.write_text(expected[path])
    for path in extra:
        path.unlink()
    print(f"{len(expected)} agents, {len(stale)} written, {len(extra)} removed")
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv[1:]))
