#!/usr/bin/env python3
"""The quorum archive: one directory per ticket, a schema-checked state and an append-only journal.

Layout (root = the project's `archive`, default ~/.local/share/quorum/<project>):
  current.json                       the ticket in progress, read by the panel
  subjects/<KEY>/subject.json        state of the ticket or epic (schema/subject.schema.json)
  subjects/<KEY>/journal.jsonl       one event per line: phases, roles, checks, waits

An epic is a subject of kind `epic` whose `children` are its tickets, in the order they run; each
ticket's own subject names its epic.

Commands (all take --archive DIR to bypass the configuration):
  new <KEY> [--title T] [--url U] [--base-branch B --base-sha S] [--kind ticket|epic] [--epic E] [--if-missing]
  event <KEY> <phase> <who> <state> <note> [--agent-id ID] [--model M] [--duration S] [--auto]
  check <KEY> <label> <value> (--ok | --ko)
  set <KEY> [--title] [--url] [--status] [--digest] [--base-branch --base-sha] [--epic] [--link TYPE:KEY]
  child <EPIC> <KEY> [--order N] [--status S] [--depends K,K] [--branch B] [--mr M] [--session NAME]
  next <EPIC>                        the ticket to work on: the one in progress, else the first pending
                                     one whose dependencies are delivered; exit 1 when none
  close <KEY>
  current [<KEY> | --clear]
  show <KEY> | path <KEY> | list | validate | digest   (digest reads stdin, prints sha256:<hex>)
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

PHASES = ("frame", "refine", "dev", "review", "ship", "rework", "run", "close")
CHILD_STATUSES = ("pending", "running", "waiting", "blocked", "delivered", "skipped")
IN_PROGRESS = ("running", "waiting", "blocked")
FINISHED = ("delivered", "skipped")
STATES = ("start", "done", "waiting", "blocked", "check")
STATUS_OF_STATE = {"waiting": "waiting", "blocked": "blocked"}
LINK_KINDS = ("blocks", "blocked-by", "relates-to", "follows")
SCHEMA = Path(__file__).resolve().parent.parent / "schema" / "subject.schema.json"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def write_json(path: Path, data: dict) -> None:
    """Atomic write: a reader (the panel) never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    with os.fdopen(fd, "w") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(tmp, path)


class Archive:
    def __init__(self, root: Path):
        self.root = root

    def dir(self, key: str) -> Path:
        if not key or "/" in key or key.startswith("."):
            raise SystemExit(f"invalid key: {key!r}")
        return self.root / "subjects" / key

    def load(self, key: str) -> dict:
        path = self.dir(key) / "subject.json"
        if not path.is_file():
            raise SystemExit(f"unknown subject: {key} (archive.py new {key})")
        return json.loads(path.read_text())

    def save(self, subject: dict) -> None:
        subject["updatedAt"] = now()
        write_json(self.dir(subject["key"]) / "subject.json", subject)

    def new(self, key: str, title: str | None, url: str | None, base: dict | None, if_missing: bool,
            kind: str = "ticket", epic: str | None = None) -> dict:
        path = self.dir(key) / "subject.json"
        if path.is_file():
            if if_missing:
                return self.load(key)
            raise SystemExit(f"subject already exists: {key}")
        stamp = now()
        subject = {"schema": 1, "key": key, "status": "open", "phase": "frame", "checks": {}, "links": [],
                   "createdAt": stamp, "updatedAt": stamp}
        if title:
            subject["title"] = title
        if url:
            subject["url"] = url
        if base:
            subject["base"] = base
        if kind == "epic":
            subject["kind"] = "epic"
            subject["children"] = []
        if epic:
            subject["epic"] = epic
        self.save(subject)
        (self.dir(key) / "journal.jsonl").touch()
        return subject

    def append(self, key: str, event: dict) -> None:
        with open(self.dir(key) / "journal.jsonl", "a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")

    def event(self, key: str, phase: str, who: str, state: str, note: str, **extra) -> dict:
        if phase not in PHASES:
            raise SystemExit(f"unknown phase: {phase} ({', '.join(PHASES)})")
        if state not in STATES:
            raise SystemExit(f"unknown state: {state} ({', '.join(STATES)})")
        if not note.strip() and not extra.get("auto"):
            raise SystemExit("a note is required: say what starts, ends or waits")
        subject = self.load(key)
        event = {"ts": now(), "key": key, "phase": phase, "who": who, "state": state, "note": note}
        event.update({k: v for k, v in extra.items() if v not in (None, False)})
        self.append(key, event)
        subject["phase"] = phase
        if phase == "rework" and who == "lead" and state == "start" and subject["status"] == "done":
            # Review feedback on a delivered ticket reopens it: the panel and the epic show it again.
            subject["status"] = "active"
            subject.pop("closedAt", None)
            subject["reworkRounds"] = subject.get("reworkRounds", 0) + 1
            self.child_status(subject, "running")
        if subject["status"] != "done":
            subject["status"] = STATUS_OF_STATE.get(state, "active")
        self.save(subject)
        self.set_current(key, phase, state)
        return event

    def child(self, epic: str, key: str, order: int | None = None, status: str | None = None,
              depends: list[str] | None = None, **fields: str | None) -> dict:
        """Add or update one ticket of an epic; the ticket's own subject, when it exists, names the epic."""
        subject = self.load(epic)
        if subject.get("kind") != "epic":
            raise SystemExit(f"{epic} is not an epic (archive.py new {epic} --kind epic)")
        if status is not None and status not in CHILD_STATUSES:
            raise SystemExit(f"unknown status: {status} ({', '.join(CHILD_STATUSES)})")
        children = subject.setdefault("children", [])
        entry = next((c for c in children if c["key"] == key), None)
        if entry is None:
            entry = {"key": key, "order": order or len(children) + 1, "status": status or "pending"}
            children.append(entry)
        if order is not None:
            entry["order"] = order
        if status is not None:
            entry["status"] = status
        if depends is not None:
            entry["dependsOn"] = depends
        entry.update({k: v for k, v in fields.items() if v is not None})
        children.sort(key=lambda c: c["order"])
        self.save(subject)
        if (self.dir(key) / "subject.json").is_file():
            ticket = self.load(key)
            if ticket.get("epic") != epic:
                ticket["epic"] = epic
                self.save(ticket)
        return entry

    def next(self, epic: str) -> tuple[str | None, str]:
        """The ticket to work on, and why; None when nothing can run."""
        children = sorted(self.load(epic).get("children", []), key=lambda c: c["order"])
        for c in children:
            if c["status"] in IN_PROGRESS:
                return c["key"], f"in progress ({c['status']})"
        done = {c["key"] for c in children if c["status"] in FINISHED}
        waiting_on = []
        for c in children:
            if c["status"] != "pending":
                continue
            missing = [d for d in c.get("dependsOn", []) if d not in done]
            if not missing:
                return c["key"], "next pending ticket"
            waiting_on.append(f"{c['key']} waits for {', '.join(missing)}")
        if waiting_on:
            return None, "; ".join(waiting_on)
        return None, "every ticket is delivered or skipped" if children else "the epic has no ticket"

    def check(self, key: str, label: str, value: str, ok: bool) -> None:
        subject = self.load(key)
        subject.setdefault("checks", {})[label] = {"value": value, "ok": ok, "at": now()}
        self.save(subject)
        self.append(key, {"ts": now(), "key": key, "phase": subject["phase"], "who": "lead", "state": "check",
                          "note": f"{label}: {value}", "ok": ok})

    def close(self, key: str, abandoned: str | None = None) -> None:
        """Close a delivered ticket, or an abandoned one with the reason: the panel shows it so, not as shipped."""
        subject = self.load(key)
        subject["status"] = "done"
        subject["closedAt"] = now()
        self.save(subject)
        if subject.get("reworkRounds"):
            self.child_status(subject, "delivered", only_from=("running", "waiting", "blocked"))
        note = f"ticket abandoned: {abandoned}" if abandoned else "ticket closed"
        self.append(key, {"ts": now(), "key": key, "phase": subject["phase"], "who": "lead", "state": "done", "note": note})
        current = self.root / "current.json"
        if current.is_file() and json.loads(current.read_text()).get("key") == key:
            current.unlink()

    def child_status(self, subject: dict, status: str, only_from: tuple[str, ...] | None = None) -> None:
        """Moves a ticket's line in its epic, when it has one, for a rework done outside the epic's lead."""
        epic = subject.get("epic")
        if not epic or not (self.dir(epic) / "subject.json").is_file():
            return
        entry = next((c for c in self.load(epic).get("children", []) if c["key"] == subject["key"]), None)
        if entry and (only_from is None or entry["status"] in only_from):
            self.child(epic, subject["key"], status=status)

    def set_current(self, key: str, phase: str, state: str) -> None:
        write_json(self.root / "current.json", {"key": key, "phase": phase, "state": state, "at": now()})

    def keys(self) -> list[str]:
        base = self.root / "subjects"
        return sorted(p.name for p in base.iterdir() if (p / "subject.json").is_file()) if base.is_dir() else []

    def validate(self) -> list[str]:
        import pylib  # noqa: F401,E402 — quorum's private library folder on sys.path
        from jsonschema import Draft202012Validator
        validator = Draft202012Validator(json.loads(SCHEMA.read_text()))
        problems = []
        for key in self.keys():
            subject = self.load(key)
            problems += [f"{key}: {'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in validator.iter_errors(subject)]
            if subject.get("key") != key:
                problems.append(f"{key}: directory and key differ ({subject.get('key')})")
            for number, line in enumerate((self.dir(key) / "journal.jsonl").read_text().splitlines(), 1):
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    problems.append(f"{key}: journal.jsonl:{number}: not JSON")
        return problems


def root_from(args: argparse.Namespace) -> Path:
    if args.archive:
        return Path(args.archive).expanduser()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from quorum_config import ConfigError, load
    try:
        return load().archive
    except ConfigError as error:
        raise SystemExit(str(error))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="archive.py", description=__doc__.split("\n")[0])
    parser.add_argument("--archive")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("new"); p.add_argument("key"); p.add_argument("--title"); p.add_argument("--url")
    p.add_argument("--base-branch"); p.add_argument("--base-sha"); p.add_argument("--if-missing", action="store_true")
    p.add_argument("--kind", choices=("ticket", "epic"), default="ticket"); p.add_argument("--epic")
    p = sub.add_parser("child"); p.add_argument("epic"); p.add_argument("key"); p.add_argument("--order", type=int)
    p.add_argument("--status"); p.add_argument("--depends")
    for name in ("--branch", "--mr", "--session"):
        p.add_argument(name)
    sub.add_parser("next").add_argument("epic")
    sub.add_parser("path").add_argument("key")
    p = sub.add_parser("event")
    for name in ("key", "phase", "who", "state", "note"):
        p.add_argument(name)
    p.add_argument("--agent-id"); p.add_argument("--model"); p.add_argument("--duration", type=int); p.add_argument("--auto", action="store_true")
    p.add_argument("--item", action="append", help="a line of what a checkpoint asks to approve (a criterion, a commit); repeatable")
    p = sub.add_parser("check"); p.add_argument("key"); p.add_argument("label"); p.add_argument("value")
    group = p.add_mutually_exclusive_group(required=True); group.add_argument("--ok", action="store_true"); group.add_argument("--ko", action="store_true")
    p = sub.add_parser("set"); p.add_argument("key")
    for name in ("--title", "--url", "--mr", "--status", "--digest", "--base-branch", "--base-sha", "--epic", "--link"):
        p.add_argument(name)
    p = sub.add_parser("close"); p.add_argument("key"); p.add_argument("--abandoned", metavar="WHY", help="the ticket is dropped, not delivered: why")
    p = sub.add_parser("current"); p.add_argument("key", nargs="?"); p.add_argument("--clear", action="store_true")
    sub.add_parser("show").add_argument("key")
    sub.add_parser("list"); sub.add_parser("validate"); sub.add_parser("digest")
    args = parser.parse_args(argv)

    if args.command == "digest":
        print("sha256:" + hashlib.sha256(sys.stdin.read().strip().encode()).hexdigest())
        return 0
    archive = Archive(root_from(args))
    if args.command == "new":
        base = {"branch": args.base_branch, "sha": args.base_sha} if args.base_sha else None
        archive.new(args.key, args.title, args.url, base, args.if_missing, args.kind, args.epic)
    elif args.command == "child":
        depends = [d for d in args.depends.split(",") if d] if args.depends is not None else None
        archive.child(args.epic, args.key, args.order, args.status, depends,
                      branch=args.branch, mr=args.mr, session=args.session)
    elif args.command == "next":
        key, why = archive.next(args.epic)
        print(f"{key}\t{why}" if key else why)
        return 0 if key else 1
    elif args.command == "path":
        archive.load(args.key)
        print(archive.dir(args.key))
    elif args.command == "event":
        archive.event(args.key, args.phase, args.who, args.state, args.note,
                      agent_id=args.agent_id, model=args.model, duration_s=args.duration, auto=args.auto, items=args.item)
    elif args.command == "check":
        archive.check(args.key, args.label, args.value, args.ok)
    elif args.command == "set":
        subject = archive.load(args.key)
        for field in ("title", "url", "mr", "status", "epic"):
            if getattr(args, field) is not None:
                subject[field] = getattr(args, field)
        if args.digest:
            subject["descriptionDigest"] = args.digest
        if args.base_sha:
            subject["base"] = {"branch": args.base_branch or subject.get("base", {}).get("branch", ""), "sha": args.base_sha}
        if args.link:
            kind, _, other = args.link.partition(":")
            if kind not in LINK_KINDS or not other or "/" in other:
                print(f"--link takes <{'|'.join(LINK_KINDS)}>:<KEY>, another ticket; the merge request goes in --mr <url>",
                      file=sys.stderr)
                return 2
            subject.setdefault("links", []).append({"type": kind, "key": other})
        archive.save(subject)
    elif args.command == "close":
        archive.close(args.key, args.abandoned)
    elif args.command == "current":
        path = archive.root / "current.json"
        if args.clear:
            path.unlink(missing_ok=True)
        elif args.key:
            subject = archive.load(args.key)
            archive.set_current(args.key, subject["phase"], "start")
        else:
            print(path.read_text() if path.is_file() else "{}")
    elif args.command == "show":
        print(json.dumps(archive.load(args.key), ensure_ascii=False, indent=2))
    elif args.command == "list":
        for key in archive.keys():
            subject = archive.load(key)
            print(f"{key}\t{subject['status']}\t{subject['phase']}\t{subject.get('title', '')}")
    elif args.command == "validate":
        problems = archive.validate()
        print("\n".join(problems) if problems else f"{len(archive.keys())} subject(s), valid")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
