import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import journal  # noqa: E402
from archive import Archive  # noqa: E402


class SummaryTest(unittest.TestCase):
    def test_skips_headings_and_labels(self):
        self.assertEqual(journal.summary("## Result\n\n**Result**: 7 tests written, all red\nmore"), "7 tests written, all red")
        self.assertEqual(journal.summary("\n# Résumé\nLa MR est prête."), "La MR est prête.")

    def test_flags_a_role_that_returned_while_waiting(self):
        self.assertTrue(journal.summary("I'll wait for the integration suite.").startswith("returned without a result"))
        self.assertTrue(journal.summary("J'attends la notification de fin des tests.").startswith("returned without a result"))

    def test_role_prefix(self):
        self.assertEqual(journal.role_of("quorum:tester"), "tester")
        self.assertIsNone(journal.role_of("general-purpose"))
        self.assertEqual(journal.role_of("team-tests", {"team-tests": "tester"}), "tester")


class StartStopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.archive = Archive(Path(self.tmp.name))
        self.archive.new("ACME-1", None, None, None, False)

    def tearDown(self):
        self.tmp.cleanup()

    def events(self):
        return [json.loads(line) for line in (self.archive.dir("ACME-1") / "journal.jsonl").read_text().splitlines()]

    def test_start_then_stop_with_duration_and_summary(self):
        journal.start(self.archive, "ACME-1", "quorum:tester", "a1", "opus")
        self.assertEqual(journal.running(self.archive, "ACME-1"), ["a1"])
        journal.stop(self.archive, "ACME-1", "quorum:tester", "a1", "## Result\n7 tests, all red")
        done = self.events()[-1]
        self.assertEqual((done["who"], done["state"], done["note"]), ("tester", "done", "7 tests, all red"))
        self.assertIsInstance(done["duration_s"], int)
        self.assertEqual(journal.running(self.archive, "ACME-1"), [])

    def test_report_is_kept_with_its_verdict(self):
        journal.start(self.archive, "ACME-1", "quorum:reviewer", "r1")
        journal.stop(self.archive, "ACME-1", "quorum:reviewer", "r1", "**Result**: 1 blocking remark\n\n<!-- verdict: changes-requested -->")
        done = self.events()[-1]
        self.assertEqual(done["verdict"], "changes-requested")
        self.assertEqual(done["note"], "1 blocking remark")
        self.assertIn("verdict: changes-requested", (self.archive.dir("ACME-1") / done["report"]).read_text())
        journal.start(self.archive, "ACME-1", "quorum:backend", "b9")
        journal.stop(self.archive, "ACME-1", "quorum:backend", "b9", "no verdict here")
        self.assertEqual(self.events()[-1]["verdict"], "missing")
        self.assertTrue(self.events()[-1]["report"].startswith("steps/02-backend"))

    def test_a_background_role_report_is_read_from_its_transcript(self):
        transcript = Path(self.tmp.name) / "agent-bg.jsonl"
        transcript.write_text("\n".join(json.dumps(e) for e in [
            {"type": "user", "message": {"content": "Analyse #4."}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "reading"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "I have what I need."}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "SubagentHandback",
                                                           "input": {"message": "**Result**: 3 questions\n\n<!-- verdict: ready -->"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": ""}]}}]) + "\n")
        journal.start(self.archive, "ACME-1", "quorum:analyst", "bg")
        journal.stop(self.archive, "ACME-1", "quorum:analyst", "bg", "", transcript=str(transcript))
        done = self.events()[-1]
        self.assertEqual((done["verdict"], done["note"], done["brief"]), ("ready", "3 questions", "steps/01-analyst.brief.md"))

    def test_a_verdict_written_as_a_plain_line_is_read(self):
        for text in ("x\n\nVERDICT: approved", "x\n\n**Verdict**: approved", "x\n<!-- verdict: approved -->"):
            self.assertEqual(journal.verdict(text), "approved", text)
        self.assertEqual(journal.verdict("the verdict depends on the tests"), "missing")

    def test_resumed_role_keeps_a_single_end(self):
        journal.start(self.archive, "ACME-1", "quorum:backend", "b1")
        journal.stop(self.archive, "ACME-1", "quorum:backend", "b1", "first report")
        journal.stop(self.archive, "ACME-1", "quorum:backend", "b1", "second report")
        ends = [e for e in self.events() if e["state"] == "done"]
        self.assertEqual([e["note"] for e in ends], ["second report"])
        self.assertEqual(self.archive.validate(), [])


class SessionHookTest(unittest.TestCase):
    """The hook end to end: attach on `archive.py event`, journal a role, detach on close."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.archive_dir = base / "archive"
        self.config = base / "config.yaml"
        self.pointers = base / "pointers"
        self.config.write_text(f"name: acme\narchive: {self.archive_dir}\nnotify: {{desktop: false}}\npanel: {{pointers: {self.pointers}}}\n")
        Archive(self.archive_dir).new("ACME-7", None, None, None, False)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, payload):
        subprocess.run([sys.executable, str(ROOT / "hooks" / "session.py")], input=json.dumps(payload), text=True,
                       check=True, env={"QUORUM_CONFIG": str(self.config), "PATH": "/usr/bin:/bin"})

    def test_attach_journal_detach(self):
        base = {"session_id": "s1", "cwd": self.tmp.name}
        self.run_hook({**base, "hook_event_name": "PostToolUse",
                       "tool_input": {"command": 'python3 "$Q/archive.py" event ACME-7 dev lead start "dev: tester first"'}})
        self.assertEqual((self.archive_dir / "sessions" / "s1").read_text(), "ACME-7")
        self.assertEqual((self.pointers / "s1").read_text(), str(self.archive_dir / "subjects" / "ACME-7"))
        self.run_hook({**base, "hook_event_name": "SubagentStart", "agent_type": "quorum:tester", "agent_id": "t1"})
        self.run_hook({**base, "hook_event_name": "SubagentStart", "agent_type": "general-purpose", "agent_id": "g1"})
        transcript = Path(self.tmp.name) / "agent-t1.jsonl"
        transcript.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "Write the red tests of ACME-7."}}) + "\n"
                              + json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}}) + "\n")
        self.run_hook({**base, "hook_event_name": "SubagentStop", "agent_type": "quorum:tester", "agent_id": "t1",
                       "last_assistant_message": "5 red tests", "agent_transcript_path": str(transcript)})
        lines = (self.archive_dir / "subjects" / "ACME-7" / "journal.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(line)["who"] for line in lines], ["tester", "tester"])
        done = json.loads(lines[-1])
        self.assertEqual(done["brief"], "steps/01-tester.brief.md")
        self.assertEqual((self.archive_dir / "subjects" / "ACME-7" / done["brief"]).read_text(), "Write the red tests of ACME-7.\n")
        self.run_hook({**base, "hook_event_name": "PostToolUse", "tool_input": {"command": "scripts/archive.py close ACME-7"}})
        self.assertFalse((self.archive_dir / "sessions" / "s1").exists())
        self.assertTrue((self.pointers / "s1").exists())  # the panel keeps showing the shipped ticket

    def test_after_a_compaction_the_lead_gets_its_ticket_back(self):
        base = {"session_id": "s5", "cwd": self.tmp.name}
        self.run_hook({**base, "hook_event_name": "PostToolUse",
                       "tool_input": {"command": 'python3 "$Q/archive.py" event ACME-7 dev lead start "dev: tester first"'}})
        Archive(self.archive_dir).event("ACME-7", "dev", "lead", "start", "dev: tester first")
        Archive(self.archive_dir).check("ACME-7", "unit orders", "3 failed", False)

        def start(source):
            out = subprocess.run([sys.executable, str(ROOT / "hooks" / "session.py")], text=True, check=True,
                                 input=json.dumps({**base, "hook_event_name": "SessionStart", "source": source}),
                                 capture_output=True, env={"QUORUM_CONFIG": str(self.config), "PATH": "/usr/bin:/bin"}).stdout
            return json.loads(out) if out.strip() else {}

        context = start("compact")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("leads ticket ACME-7", context)
        self.assertIn("phase dev", context)
        self.assertIn("dev: tester first", context)
        self.assertIn("unit orders: 3 failed", context)
        self.assertIn("archive.py show ACME-7", context)
        self.assertNotIn("hookSpecificOutput", start("startup"))

    def test_recording_a_child_ticket_keeps_the_epic_session_on_the_epic(self):
        base = {"session_id": "s4", "cwd": self.tmp.name, "hook_event_name": "PostToolUse"}
        self.run_hook({**base, "tool_input": {"command": 'python3 "$Q/archive.py" new ACME-1 --kind epic --if-missing'}})
        self.run_hook({**base, "tool_input": {"command": 'python3 "$Q/archive.py" new ACME-7 --epic ACME-1 --if-missing --title x'}})
        self.assertEqual((self.archive_dir / "sessions" / "s4").read_text(), "ACME-1")

    def test_an_attach_command_from_the_configuration(self):
        self.config.write_text(self.config.read_text() + "attach: {commands: [team-journal]}\n")
        base = {"session_id": "s2", "cwd": self.tmp.name, "hook_event_name": "PostToolUse"}
        self.run_hook({**base, "tool_input": {"command": 'team-journal ACME-7 dev lead demarre "go"'}})
        self.assertEqual((self.archive_dir / "sessions" / "s2").read_text(), "ACME-7")
        self.run_hook({**base, "tool_input": {"command": "team-journal ACME-7 --fin"}})
        self.assertFalse((self.archive_dir / "sessions" / "s2").exists())

    def test_a_ticket_of_an_epic_journals_what_its_session_waits_for_once(self):
        base = {"session_id": "s3", "cwd": self.tmp.name}
        self.run_hook({**base, "hook_event_name": "PostToolUse",
                       "tool_input": {"command": 'python3 "$Q/archive.py" event ACME-7 dev lead start "dev"'}})
        self.run_hook({**base, "hook_event_name": "Notification", "message": "Claude needs your permission to use Bash"})
        journal_file = self.archive_dir / "subjects" / "ACME-7" / "journal.jsonl"
        self.assertEqual(journal_file.read_text(), "")  # not in an epic: nothing written
        archive = Archive(self.archive_dir)
        ticket = archive.load("ACME-7"); ticket["epic"] = "ACME-100"; archive.save(ticket)
        for _ in range(2):
            self.run_hook({**base, "hook_event_name": "Notification", "message": "Claude needs your permission to use Bash"})
        events = [json.loads(line) for line in journal_file.read_text().splitlines()]
        self.assertEqual([(e["state"], e["note"]) for e in events],
                         [("waiting", "session waits: Claude needs your permission to use Bash")])
        self.assertTrue(events[-1]["auto"])
        archive.close("ACME-7")
        self.run_hook({**base, "hook_event_name": "Notification", "message": "Claude is waiting for your input"})
        self.assertEqual(json.loads(journal_file.read_text().splitlines()[-1])["note"], "ticket closed")


if __name__ == "__main__":
    unittest.main()
