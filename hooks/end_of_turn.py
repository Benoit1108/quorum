#!/usr/bin/env python3
"""Stop hook: run the configured checks on the touched files before handing back (scripts/end_of_turn.py)."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def main() -> int:
    payload = json.load(sys.stdin)
    if payload.get("stop_hook_active"):
        return 0
    try:
        import end_of_turn as eot
        import journal
        from archive import Archive
        from quorum_config import ConfigError, load
        cwd = Path(payload.get("cwd") or ".")
        try:
            config = load(cwd)
        except ConfigError:
            return 0
        how = "block"
        link = journal.session_file(config.archive, payload.get("session_id") or "-")
        if link.is_file():
            key = link.read_text().strip()
            path = Archive(config.archive).dir(key) / "journal.jsonl"
            events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []
            how = eot.mode(events)
            if how == "quiet":
                return 0
        repo = Path(subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
                                   capture_output=True, text=True, timeout=10).stdout.strip() or cwd)
        checks = config.get("checks", {})
        failures = eot.run(repo, eot.plan(checks, eot.touched_files(repo)), checks)
    except Exception as error:  # noqa: BLE001 — a broken check must not trap the session
        print(f"quorum end_of_turn: {error}", file=sys.stderr)
        return 0
    if failures and how == "advise":
        print(json.dumps({"systemMessage": "quorum end-of-turn checks fail, expected before the developer's report "
                          "(red tests):\n\n" + "\n\n".join(failures)[:2000]}))
    elif failures:
        print(json.dumps({"decision": "block", "reason": "quorum end-of-turn checks failed on the files you touched; fix them before handing back:\n\n" + "\n\n".join(failures)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
