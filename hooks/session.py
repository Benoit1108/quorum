#!/usr/bin/env python3
"""Hooks that follow a ticket through a session.

  PostToolUse (Bash)          an `archive.py new|event <KEY>` attaches the session to the ticket
                              (not `new <KEY> --epic <EPIC>`, the epic's lead recording a child),
                              `archive.py close <KEY>` detaches it; a `waiting` or `blocked` event
                              notifies the user.
  SubagentStart / Stop        journal every quorum role of the attached ticket (scripts/journal.py).
  Notification                Claude waits for you in an attached session: desktop notification
                              titled by the kind of wait, with a button opening a background session;
                              for a ticket of an epic, a `waiting` event in its journal too.
  SessionStart                copy the pack's path-scoped rules into the repository (scripts/rules_sync.py).
Silent outside a configured project; never blocks the session on its own failure.
"""
import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

# The command quotes the script path (`python3 "$Q/archive.py" event …`): the closing quote is allowed.
ARCHIVE_CALL = re.compile(r"(?:archive\.py|quorum-archive)[\"']?\s+(?:--archive\s+\S+\s+)?(new|event|close)\s+(.+)")


def other_call(command: str, commands: list[str]) -> tuple[str, list[str]] | None:
    """`attach.commands` of the configuration: other commands that journal a ticket, called as
    `<command> <KEY> ...` (an existing team's journal during a migration). `--fin`, `--close` or
    `close` among the arguments detach the session; anything else attaches it."""
    for name in commands:
        match = re.search(rf"(?:^|[\s/;&|]){re.escape(name)}\s+(.+)", command)
        if match:
            args = shlex.split(match.group(1), posix=True)
            verb = "close" if any(a in ("--fin", "--close", "close") for a in args[1:]) else "event"
            return verb, args
    return None


def wait_in_journal(archive, key: str, message: str) -> None:
    """A ticket run by an epic lives in a background session nobody watches: what it waits for
    (an answer, a permission) goes to its journal, where the epic's panel shows it. Once per wait."""
    subject = archive.load(key)
    if not subject.get("epic") or subject.get("status") == "done":
        return
    lines = (archive.dir(key) / "journal.jsonl").read_text().splitlines()
    if lines and json.loads(lines[-1]).get("state") == "waiting":
        return  # already waiting: a question of the lead, or this same wait
    note = f"session waits: {message or 'input needed'}"
    archive.event(key, subject["phase"], "lead", "waiting", note, auto=True)


def setup() -> None:
    """First session start without PyYAML or jsonschema: install them in quorum's own folder."""
    import pylib
    if not pylib.missing():
        return
    error = pylib.install()
    message = (f"quorum installed its Python libraries in {pylib.PYLIB}." if not error else
               f"quorum could not install PyYAML and jsonschema ({error}). Run: "
               f"python3 -m pip install --target {pylib.PYLIB} pyyaml jsonschema")
    print(json.dumps({"systemMessage": message}))


def handle(payload: dict) -> None:
    if payload.get("hook_event_name") == "SessionStart":
        setup()
    import journal
    import notify
    from archive import Archive
    from quorum_config import ConfigError, load

    try:
        config = load(Path(payload.get("cwd") or "."))
    except ConfigError:
        return
    archive = Archive(config.archive)
    event = payload.get("hook_event_name")
    if event == "SessionStart":
        import rules_sync
        if config.get("knowledge.rules"):
            _, sources, target = rules_sync.resolve(Path(payload.get("cwd") or "."))
            rules_sync.apply(sources, target)
        session = payload.get("session_id") or ""
        if session:
            # The panel reads its settings beside the session's pointer: it cannot read the YAML itself.
            pointer = journal.pointer_file(session, Path(config.get("panel.pointers", str(journal.POINTERS))).expanduser())
            pointer.parent.mkdir(parents=True, exist_ok=True)
            pointer.with_name(pointer.name + ".panel.json").write_text(
                json.dumps({"colors": config.get("panel.colors", {}) or {}, "spinner": config.get("panel.spinner", True) is not False}))
        return
    session = payload.get("session_id") or ""
    if not session:
        return
    link = journal.session_file(config.archive, session)

    if event == "PostToolUse":
        command = (payload.get("tool_input") or {}).get("command", "")
        match = ARCHIVE_CALL.search(command)
        if match:
            verb, rest = match.group(1), shlex.split(match.group(2), posix=True)
        else:
            other = other_call(command, config.get("attach.commands", []) or [])
            if not other:
                return
            verb, rest = other
            rest = rest[:1]  # its own arguments are not archive.py's: attach or detach only
        key = rest[0] if rest else ""
        if verb == "new" and "--epic" in rest:
            return  # the epic's lead records a child ticket: its session stays on the epic
        pointer = journal.pointer_file(session, Path(config.get("panel.pointers", str(journal.POINTERS))).expanduser())
        if verb == "close":
            # The session leaves the ticket; the panel keeps showing it, shipped, until the next one.
            link.unlink(missing_ok=True)
            return
        link.parent.mkdir(parents=True, exist_ok=True)
        link.write_text(key)
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_text(str(archive.dir(key)))
        if verb == "event" and len(rest) >= 5 and rest[3] in ("waiting", "blocked"):
            kind = "blocked" if rest[3] == "blocked" else notify.kind_of(rest[4], archive.dir(key) / "question.md")
            notify.send(config.get("notify", {}), key, kind, rest[4], language=config.get("owner.language"),
                        session=session, config_dir=payload.get("cwd"))
        return

    key = link.read_text().strip() if link.is_file() else ""
    if not key:
        return
    if event == "Notification":
        message = payload.get("message") or ""
        question = archive.dir(key) / "question.md"
        kind = notify.kind_of(message, question)
        body = notify.question_line(question) if kind == "question" else message
        notify.send(config.get("notify", {}), key, kind, body or message, language=config.get("owner.language"),
                    session=session, config_dir=payload.get("cwd"))
        wait_in_journal(archive, key, message)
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
        journal.stop(archive, key, agent_type, agent_id, payload.get("last_assistant_message") or "", aliases,
                     payload.get("agent_transcript_path"))


def main() -> int:
    try:
        handle(json.load(sys.stdin))
    except Exception as error:  # noqa: BLE001 — journaling must never stop the session
        print(f"quorum session hook: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
