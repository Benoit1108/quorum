#!/usr/bin/env python3
"""Follow one ticket's journal for its epic's lead: one line per event the lead must act on.

Meant to run under Claude Code's Monitor, one per ticket session: each printed line reaches the epic's
lead as a notice, which a cross-session idle notice does not always do. It prints what is new after it
starts, and exits once the ticket is closed.

  python3 follow.py <KEY> [--archive DIR] [--every SECONDS]

Lines: `<KEY> asks: …` (a question or checkpoint, question.md written), `<KEY> blocked: …`,
`<KEY> waits for a permission: …` (the user answers with claude attach), `<KEY> answered: …` (the user
answered in the ticket's session directly), `<KEY> closed`.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def line_for(key: str, event: dict) -> str | None:
    note, state, auto = (event.get("note") or "").strip(), event.get("state"), event.get("auto")
    if event.get("who") == "lead" and state == "done" and note == "ticket closed":
        return f"{key} closed"
    if auto:
        if state == "waiting" and note.startswith("session waits"):
            return f"{key} waits for a permission: {note}" if "permission" in note else None
        return None
    if event.get("who") == "lead" and state == "waiting":
        return f"{key} asks: {note}"
    if event.get("who") == "lead" and state == "blocked":
        return f"{key} blocked: {note}"
    if event.get("who") == "you" and state == "done":
        return f"{key} answered: {note}"
    return None


def follow(journal: Path, key: str, every: float, out=print) -> None:
    # A line is known by its text, not its position: a role's end may rewrite the journal (journal.stop).
    seen = set(journal.read_text().splitlines()) if journal.is_file() else set()
    while True:
        for raw in journal.read_text().splitlines() if journal.is_file() else []:
            if raw in seen:
                continue
            seen.add(raw)
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            text = line_for(key, event)
            if text:
                out(text)
                sys.stdout.flush()
                if text.endswith(" closed"):
                    return
        time.sleep(every)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("key")
    parser.add_argument("--archive")
    parser.add_argument("--every", type=float, default=10)
    args = parser.parse_args()
    from archive import Archive, root_from
    follow(Archive(root_from(args)).dir(args.key) / "journal.jsonl", args.key, args.every)
    return 0


if __name__ == "__main__":
    sys.exit(main())
