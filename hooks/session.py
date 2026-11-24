#!/usr/bin/env python3
"""Hooks that follow a ticket through a session.

  PostToolUse (Bash)          an `archive.py new|event <KEY>` attaches the session to the ticket,
                              `archive.py close <KEY>` detaches it; a `waiting` or `blocked` event
                              notifies the user.
  SubagentStart / Stop        journal every quorum role of the attached ticket (scripts/journal.py).
  Notification                Claude waits for you in an attached session: desktop notification.
Silent outside a configured project; never blocks the session on its own failure.
"""
import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

ARCHIVE_CALL = re.compile(r"archive\.py\s+(?:--archive\s+\S+\s+)?(new|event|close)\s+(.+)")


def handle(payload: dict) -> None:
    import journal
    import notify
    from archive import Archive
    from quorum_config import ConfigError, load

    try:
        config = load(Path(payload.get("cwd") or "."))
    except ConfigError:
        return
    archive = Archive(config.archive)
    session = payload.get("session_id") or ""
    if not session:
        return
    link = journal.session_file(config.archive, session)
    event = payload.get("hook_event_name")

    if event == "PostToolUse":
        match = ARCHIVE_CALL.search((payload.get("tool_input") or {}).get("command", ""))
        if not match:
            return
        verb, rest = match.group(1), shlex.split(match.group(2), posix=True)
        key = rest[0] if rest else ""
        pointer = journal.pointer_file(session, Path(config.get("panel.pointers", str(journal.POINTERS))).expanduser())
        if verb == "close":
            link.unlink(missing_ok=True)
            pointer.unlink(missing_ok=True)
            return
        link.parent.mkdir(parents=True, exist_ok=True)
        link.write_text(key)
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_text(str(archive.dir(key)))
        if verb == "event" and len(rest) >= 5 and rest[3] in ("waiting", "blocked"):
            title = "your turn" if rest[3] == "waiting" else "blocked"
            notify.send(config.get("notify", {}), key, title, rest[4])
        return

    key = link.read_text().strip() if link.is_file() else ""
    if not key:
        return
    if event == "Notification":
        notify.send(config.get("notify", {}), key, "Claude is waiting", payload.get("message") or "")
        return
    agent_type = payload.get("agent_type") or ""
    aliases = config.get("aliases", {}) or {}
    role = journal.role_of(agent_type, aliases)
    if not role:
        return
    agent_id = payload.get("agent_id") or ""
    if event == "SubagentStart":
        model = config.get(f"members.{role}.model") or ""
        journal.start(archive, key, agent_type, agent_id, model, aliases)
    elif event == "SubagentStop":
        journal.stop(archive, key, agent_type, agent_id, payload.get("last_assistant_message") or "", aliases)


def main() -> int:
    try:
        handle(json.load(sys.stdin))
    except Exception as error:  # noqa: BLE001 — journaling must never stop the session
        print(f"quorum session hook: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
