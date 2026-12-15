#!/usr/bin/env python3
"""Tokens spent on a ticket, per role, read from Claude Code's own transcripts. An order of magnitude.

  python3 tokens.py <KEY> [<KEY> …] [--json] [--projects DIR] [--archive DIR]

Roles: each `start` of the ticket's journal names a subagent (`agent_id`), whose transcript is
`<projects>/*/<session>/subagents/agent-<id>.jsonl`. The lead: every session that called
`archive.py <verb> <KEY>`; its turns count for the last ticket it named, so an epic lead's turns go
to the epic, a ticket session's to its ticket. A message streamed in several lines counts once.

Columns: `input` (fresh input, cache writes included), `cached` (cache reads, about a tenth of the
price), `output` (thinking included). Nothing is sent anywhere: the transcripts stay on the machine.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

PROJECTS = Path.home() / ".claude" / "projects"
CALL = re.compile(r"archive\.py\"?\s+(?:--archive\s+\S+\s+)?(?:new|event|check|set|close|child|show)\s+\"?([A-Z][A-Z0-9]*-\d+)")


def usage_of(entry: dict) -> tuple[str, dict] | None:
    message = entry.get("message")
    if entry.get("type") != "assistant" or not isinstance(message, dict) or not message.get("usage"):
        return None
    return message.get("id") or entry.get("uuid") or "", message["usage"]


def add(total: dict, usage: dict) -> None:
    total["input"] = total.get("input", 0) + usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
    total["cached"] = total.get("cached", 0) + usage.get("cache_read_input_tokens", 0)
    total["output"] = total.get("output", 0) + usage.get("output_tokens", 0)


def lines(path: Path):
    try:
        with open(path, errors="ignore") as handle:
            for line in handle:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def sum_file(path: Path) -> dict:
    total, seen = {}, set()
    for entry in lines(path):
        found = usage_of(entry)
        if found and found[0] not in seen:
            seen.add(found[0])
            add(total, found[1])
    return total


def commands_of(entry: dict) -> list[str]:
    message = entry.get("message")
    if entry.get("type") != "assistant" or not isinstance(message, dict) or not isinstance(message.get("content"), list):
        return []
    return [str((part.get("input") or {}).get("command", "")) for part in message["content"]
            if isinstance(part, dict) and part.get("type") == "tool_use"]


def lead_by_key(path: Path, keys: set[str]) -> dict[str, dict]:
    """The session's turns, each counted for the last ticket an archive.py call named before it."""
    out: dict[str, dict] = {}
    current, seen = None, set()
    for entry in lines(path):
        for command in commands_of(entry):
            named = CALL.findall(command)
            if named:
                current = named[-1]
        found = usage_of(entry)
        if found and current in keys and found[0] not in seen:
            seen.add(found[0])
            add(out.setdefault(current, {}), found[1])
    return out


def agents_of(journal: Path) -> dict[str, str]:
    """agent_id → role, from the journal's starts."""
    return {e["agent_id"]: e.get("who", "?") for e in lines(journal) if e.get("agent_id") and e.get("state") == "start"}


def measure(keys: list[str], archive_dir: Path, projects: Path) -> dict[str, dict[str, dict]]:
    result: dict[str, dict[str, dict]] = {key: {} for key in keys}
    for key in keys:
        for agent, role in agents_of(archive_dir / key / "journal.jsonl").items():
            for transcript in projects.glob(f"*/*/subagents/agent-{agent}.jsonl"):
                total = sum_file(transcript)
                if total:
                    bucket = result[key].setdefault(role, {})
                    for field, value in total.items():
                        bucket[field] = bucket.get(field, 0) + value
                    bucket["runs"] = bucket.get("runs", 0) + 1
    wanted = set(keys)
    for session in projects.glob("*/*.jsonl"):
        try:
            text = session.read_text(errors="ignore")
        except OSError:
            continue
        if "archive.py" not in text or not any(key in text for key in keys):
            continue
        for key, total in lead_by_key(session, wanted).items():
            bucket = result[key].setdefault("lead", {})
            for field, value in total.items():
                bucket[field] = bucket.get(field, 0) + value
            bucket["sessions"] = bucket.get("sessions", 0) + 1
    return result


def human(n: int) -> str:
    return f"{n / 1e6:.1f} M" if n >= 1e6 else f"{n / 1e3:.0f} k"


def table(result: dict[str, dict[str, dict]]) -> str:
    rows = []
    for key, roles in result.items():
        if not roles:
            rows.append(f"{key}: no transcript found")
            continue
        total = {f: sum(r.get(f, 0) for r in roles.values()) for f in ("input", "cached", "output")}
        rows.append(f"{key}  input {human(total['input'])} · cached {human(total['cached'])} · output {human(total['output'])}")
        for role, t in sorted(roles.items(), key=lambda kv: -kv[1].get("output", 0)):
            runs = f" ×{t['runs']}" if t.get("runs", 1) > 1 else ""
            rows.append(f"  {role + runs:<16} input {human(t.get('input', 0)):>7} · cached {human(t.get('cached', 0)):>7}"
                        f" · output {human(t.get('output', 0)):>6}")
    return "\n".join(rows)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("keys", nargs="+")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--projects", type=Path, default=PROJECTS)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args(argv)
    if args.archive:
        subjects = args.archive / "subjects"
    else:
        from quorum_config import load
        subjects = Path(load(Path.cwd()).archive) / "subjects"
    result = measure(args.keys, subjects, args.projects)
    print(json.dumps(result, indent=2) if args.json else table(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
