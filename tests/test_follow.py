import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import follow  # noqa: E402


class FollowTest(unittest.TestCase):
    def test_lines_the_epic_lead_acts_on(self):
        cases = [
            ({"who": "lead", "state": "waiting", "note": "checkpoint 2"}, "ACME-2 asks: checkpoint 2"),
            ({"who": "lead", "state": "blocked", "note": "tests red"}, "ACME-2 blocked: tests red"),
            ({"who": "you", "state": "done", "note": "go"}, "ACME-2 answered: go"),
            ({"who": "lead", "state": "waiting", "note": "session waits: Claude needs your permission", "auto": True},
             "ACME-2 waits for a permission: session waits: Claude needs your permission"),
            ({"who": "lead", "state": "waiting", "note": "session waits: Claude is waiting for your input", "auto": True}, None),
            ({"who": "tester", "state": "done", "note": "5 red", "auto": True}, None),
            ({"who": "lead", "state": "done", "note": "ticket closed"}, "ACME-2 closed"),
        ]
        for event, expected in cases:
            self.assertEqual(follow.line_for("ACME-2", event), expected, event)

    def test_prints_only_what_is_new_and_stops_when_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "journal.jsonl"
            journal.write_text(json.dumps({"who": "lead", "state": "waiting", "note": "old question"}) + "\n")
            got = []
            worker = threading.Thread(target=follow.follow, args=(journal, "ACME-2", 0.05, got.append))
            worker.start()
            time.sleep(0.2)
            with journal.open("a") as handle:
                handle.write(json.dumps({"who": "lead", "state": "waiting", "note": "new question"}) + "\n")
                handle.write(json.dumps({"who": "lead", "state": "done", "note": "ticket closed"}) + "\n")
            worker.join(timeout=3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(got, ["ACME-2 asks: new question", "ACME-2 closed"])


if __name__ == "__main__":
    unittest.main()
