#!/usr/bin/env python3
"""How each ticket went, read from its archive: what the lead's checks caught, how often work went
back, how many review loops, how much the user was asked. To compare the team before and after a
change of its prompts or rules.

  python3 metrics.py [<KEY> …] [--since YYYY-MM-DD] [--tokens] [--json] [--archive DIR]

Without keys: every ticket of the archive (epics left out), oldest first. `--tokens` adds the total of
`tokens.py` (reads Claude Code's local transcripts, slower). Nothing leaves the machine.

Columns:
  checks      the lead's re-runs, and how many failed (`check … --ko`): what a report claimed and was not
  sent back   role runs started right after a failed check or a failing verdict (changes-requested,
              partial, blocked): work that went back; `runs` in --json gives every role's runs
  review      reviewer runs, i.e. review loops
  verdicts    role verdicts other than a success (changes-requested, partial, blocked, open-questions)
  asked       the user's answers (`you`), and the lead's waits
  rework      rework rounds after delivery (human review)
  hours       from the first to the last event of the ticket
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SUCCESS = {"ready", "red", "done", "approved"}
NOT_ROLES = {"lead", "you"}


def ticket(subjects: Path, key: str) -> dict | None:
    folder = subjects / key
    try:
        subject = json.loads((folder / "subject.json").read_text())
    except (OSError, ValueError):
        return None
    events = []
    journal = folder / "journal.jsonl"
    if journal.is_file():
        for line in journal.read_text().splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
    runs = Counter(e["who"] for e in events if e.get("state") == "done" and e.get("who") not in NOT_ROLES)
    checks = [e for e in events if e.get("state") == "check"]
    stamps = sorted(e["ts"] for e in events if e.get("ts"))
    hours = 0.0
    if len(stamps) > 1:
        hours = (datetime.fromisoformat(stamps[-1]) - datetime.fromisoformat(stamps[0])).total_seconds() / 3600
    verdicts = Counter(e["verdict"] for e in events if e.get("verdict") and e["verdict"] not in SUCCESS)
    sent_back, pending = 0, False
    for e in events:
        if e.get("state") == "check" and e.get("ok") is False:
            pending = True
        elif e.get("state") == "done" and e.get("verdict") in ("changes-requested", "partial", "blocked"):
            pending = True
        elif e.get("state") == "start" and e.get("who") not in NOT_ROLES and pending:
            sent_back, pending = sent_back + 1, False
    return {
        "key": key, "kind": subject.get("kind", "ticket"), "status": subject.get("status"),
        "start": stamps[0][:10] if stamps else "",
        "checks": len(checks), "checks_failed": sum(1 for e in checks if e.get("ok") is False),
        "runs": dict(runs), "sent_back": sent_back,
        "review_loops": runs.get("reviewer", 0), "verdicts": dict(verdicts),
        "asked": sum(1 for e in events if e.get("who") == "you"),
        "waits": sum(1 for e in events if e.get("who") == "lead" and e.get("state") == "waiting"),
        "rework": subject.get("reworkRounds", 0), "hours": round(hours, 1),
    }


def collect(subjects: Path, keys: list[str], since: str = "") -> list[dict]:
    names = keys or sorted(p.name for p in subjects.iterdir() if (p / "subject.json").is_file())
    rows = [r for r in (ticket(subjects, k) for k in names) if r]
    if not keys:
        rows = [r for r in rows if r["kind"] != "epic"]
    if since:
        rows = [r for r in rows if r["start"] >= since]
    return sorted(rows, key=lambda r: r["start"])


def table(rows: list[dict]) -> str:
    out = [f"{'ticket':<12}{'start':<12}{'checks':>9}{'sent back':>11}{'review':>8}{'asked':>7}{'rework':>8}{'hours':>7}  verdicts"]
    for r in rows:
        verdicts = ", ".join(f"{v} {n}" for v, n in r["verdicts"].items())
        tokens = f"  · {r['tokens'] / 1e6:.0f} M tokens" if r.get("tokens") else ""
        out.append(f"{r['key']:<12}{r['start']:<12}{r['checks_failed']:>4} / {r['checks']:<3}{r['sent_back']:>9}"
                   f"{r['review_loops']:>8}{r['asked']:>7}{r['rework']:>8}{r['hours']:>7}  {verdicts}{tokens}")
    if rows:
        n = len(rows)
        failed, total = sum(r["checks_failed"] for r in rows), sum(r["checks"] for r in rows)
        out.append(f"\n{n} tickets · checks failed {failed}/{total} ({100 * failed / max(total, 1):.0f} %) · "
                   f"sent back {sum(r['sent_back'] for r in rows) / n:.1f} per ticket · "
                   f"review loops {sum(r['review_loops'] for r in rows) / n:.1f} · "
                   f"user answers {sum(r['asked'] for r in rows) / n:.1f} · rework {sum(r['rework'] for r in rows)}")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("keys", nargs="*")
    parser.add_argument("--since", default="")
    parser.add_argument("--tokens", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args(argv)
    if args.archive:
        root = args.archive.expanduser()
    else:
        from quorum_config import ConfigError, load
        try:
            root = Path(load(Path.cwd()).archive)
        except ConfigError as error:
            raise SystemExit(str(error))
    rows = collect(root / "subjects", args.keys, args.since)
    if args.tokens and rows:
        import tokens
        measured = tokens.measure([r["key"] for r in rows], root / "subjects", tokens.PROJECTS)
        for r in rows:
            r["tokens"] = sum(t.get(f, 0) for t in measured.get(r["key"], {}).values() for f in ("input", "cached", "output"))
    print(json.dumps(rows, indent=2) if args.json else table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
