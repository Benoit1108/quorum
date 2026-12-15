import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import tokens as T  # noqa: E402


def turn(mid, out, command=None):
    content = [{"type": "tool_use", "input": {"command": command}}] if command else []
    return {"type": "assistant", "message": {"id": mid, "content": content,
            "usage": {"input_tokens": 1, "cache_creation_input_tokens": 9, "cache_read_input_tokens": 100, "output_tokens": out}}}


class TokensTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.archive, self.projects = root / "subjects", root / "projects"
        (self.archive / "ACME-1").mkdir(parents=True)
        (self.archive / "ACME-1" / "journal.jsonl").write_text(
            json.dumps({"who": "tester", "state": "start", "agent_id": "a1"}) + "\n")
        session = self.projects / "proj" / "s1.jsonl"
        (self.projects / "proj" / "s1" / "subagents").mkdir(parents=True)
        lines = [turn("m0", 7), turn("m1", 5, 'python3 "$Q/archive.py" event ACME-1 dev lead start "x"'),
                 turn("m1", 5), turn("m2", 3, "python3 archive.py event EPIC-9 run lead start x"), turn("m3", 2)]
        session.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        (self.projects / "proj" / "s1" / "subagents" / "agent-a1.jsonl").write_text(json.dumps(turn("t1", 40)) + "\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_roles_from_the_journal_and_lead_turns_by_last_named_ticket(self):
        result = T.measure(["ACME-1"], self.archive, self.projects)["ACME-1"]
        self.assertEqual(result["tester"]["output"], 40)
        # m0 precedes any call; m1 counts once although streamed twice; m2 onwards belongs to EPIC-9.
        self.assertEqual(result["lead"]["output"], 5)
        self.assertEqual(result["lead"]["input"], 10)
        self.assertEqual(result["lead"]["cached"], 100)


if __name__ == "__main__":
    unittest.main()
