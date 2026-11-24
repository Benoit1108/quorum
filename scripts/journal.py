"""Automatic journal of the roles: what the SubagentStart / SubagentStop hooks write.

The lead only journals phases, checkpoints and its own checks; every quorum role is journaled
here, with its model, duration and the first useful line of its final message. Kept pure enough
to test: the hook passes the payload and the archive.
"""
from __future__ import annotations

import fcntl
import json
import re
from datetime import datetime
from pathlib import Path

from archive import Archive, now

HEADING = re.compile(r"^\s*(#+\s*|\*\*)?(result|résultat|summary|résumé)\b[*:\s]*$", re.I)
LABEL = re.compile(r"^\s*\*\*(result|résultat|summary|résumé)\*\*\s*:?\s*", re.I)
VERDICT = re.compile(r"<!--\s*verdict:\s*([a-z][a-z-]*)\s*-->")
WAITING = re.compile(r"^(i'?ll wait|i am waiting|waiting for|j.attends|en attente)", re.I)


def summary(message: str, width: int = 140) -> str:
    """First meaningful line of a role's final message; headings like `## Result` are skipped.
    A message that only says it is waiting gets flagged: the role returned without a result."""
    for line in message.splitlines():
        if not line.strip() or HEADING.match(line) or VERDICT.search(line):
            continue
        text = LABEL.sub("", line).strip().lstrip("#").strip()[:width]
        return f"returned without a result (waiting on a background task): {text}" if WAITING.match(text) else text
    return ""


def verdict(message: str) -> str:
    """The last verdict line of a report, or `missing` (the lead then reruns the role once)."""
    found = VERDICT.findall(message)
    return found[-1] if found else "missing"


def save_report(archive: Archive, key: str, role: str, message: str) -> str:
    """Keep the full report as steps/NN-<role>.md; returns its path relative to the subject."""
    steps = archive.dir(key) / "steps"
    steps.mkdir(exist_ok=True)
    number = len(list(steps.glob("*.md"))) + 1
    path = steps / f"{number:02d}-{role}.md"
    path.write_text(message.rstrip() + "\n")
    return str(path.relative_to(archive.dir(key)))


def role_of(agent_type: str, aliases: dict | None = None) -> str | None:
    """`quorum:tester` → tester; a type listed in the configuration's `aliases` → its role."""
    if agent_type.startswith("quorum:"):
        return agent_type.split(":", 1)[1]
    return (aliases or {}).get(agent_type)


def start(archive: Archive, key: str, agent_type: str, agent_id: str, model: str = "", aliases: dict | None = None) -> None:
    phase = archive.load(key)["phase"]
    archive.append(key, {"ts": now(), "key": key, "phase": phase, "who": role_of(agent_type, aliases), "state": "start",
                         "note": "", "agent_id": agent_id, "model": model, "auto": True})


def stop(archive: Archive, key: str, agent_type: str, agent_id: str, message: str, aliases: dict | None = None) -> None:
    """Write the end of a role. A role resumed by SendMessage ends twice for one start: the
    previous end, written since its last start, is replaced by this one."""
    path = archive.dir(key) / "journal.jsonl"
    with open(path, "r+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        events = [json.loads(line) for line in handle.read().splitlines() if line.strip()]
        starts = [i for i, e in enumerate(events) if e.get("agent_id") == agent_id and e.get("state") == "start"]
        last_start = starts[-1] if starts else None
        if last_start is not None:
            events = [e for i, e in enumerate(events)
                      if not (i > last_start and e.get("agent_id") == agent_id and e.get("state") == "done")]
        began = events[last_start]["ts"] if last_start is not None else None
        duration = int((datetime.fromisoformat(now()) - datetime.fromisoformat(began)).total_seconds()) if began else None
        phase = archive.load(key)["phase"]
        role = role_of(agent_type, aliases) or "role"
        report = save_report(archive, key, role, message) if message.strip() else None
        events.append({"ts": now(), "key": key, "phase": phase, "who": role, "state": "done",
                       "note": summary(message), "agent_id": agent_id, "duration_s": duration, "auto": True,
                       "verdict": verdict(message), **({"report": report} if report else {})})
        handle.seek(0)
        handle.truncate()
        handle.write("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events))


def running(archive: Archive, key: str) -> list[str]:
    """Agent ids started and not yet done: the end-of-turn check stays quiet while one runs."""
    open_ids: dict[str, bool] = {}
    for line in (archive.dir(key) / "journal.jsonl").read_text().splitlines():
        event = json.loads(line)
        if event.get("agent_id"):
            open_ids[event["agent_id"]] = event.get("state") == "start"
    return [agent for agent, is_open in open_ids.items() if is_open]


def session_file(archive_root: Path, session_id: str) -> Path:
    return archive_root / "sessions" / session_id


POINTERS = Path("~/.local/share/quorum/sessions").expanduser()


def pointer_file(session_id: str, base: Path = POINTERS) -> Path:
    """Where the panel looks: it has no YAML parser, so the hook leaves it the subject directory."""
    return base / session_id
