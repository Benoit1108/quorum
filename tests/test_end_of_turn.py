import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import end_of_turn as eot  # noqa: E402

CHECKS = {
    "back": {"paths": ["api/*"], "root": "api", "lint": "lint {files}", "types": "types {files}", "test": "never on stop"},
    "front": {"paths": ["web/*"], "lint": "eslint", "onStop": ["lint"]},
}


class PlanTest(unittest.TestCase):
    def test_runs_only_the_zones_touched_with_paths_relative_to_their_root(self):
        runs = eot.plan(CHECKS, ["api/src/a.php", "README.md"])
        self.assertEqual([(z, n, f) for z, n, _, f in runs], [("back", "lint", ["src/a.php"]), ("back", "types", ["src/a.php"])])

    def test_on_stop_selects_the_checks(self):
        self.assertEqual([n for _, n, _, _ in eot.plan(CHECKS, ["web/app.ts"])], ["lint"])


class QuietTest(unittest.TestCase):
    def test_quiet_while_a_role_runs(self):
        self.assertEqual(eot.mode([{"agent_id": "b", "who": "backend", "state": "start", "phase": "dev"}]), "quiet")

    def test_advises_in_dev_until_a_developer_reports_after_the_tester(self):
        tester = [{"phase": "dev", "agent_id": "t", "who": "tester", "state": "start"},
                  {"phase": "dev", "agent_id": "t", "who": "tester", "state": "done"}]
        lead = [{"phase": "dev", "who": "lead", "state": "check"}]
        backend = [{"phase": "dev", "agent_id": "b", "who": "backend", "state": "start"},
                   {"phase": "dev", "agent_id": "b", "who": "backend", "state": "done"}]
        self.assertEqual(eot.mode(tester + lead), "advise")
        self.assertEqual(eot.mode(tester + backend + lead), "block")
        self.assertEqual(eot.mode(tester + backend + [{**e, "agent_id": "t2"} for e in tester]), "advise")

    def test_blocks_from_review_on(self):
        events = [{"phase": "dev", "agent_id": "t", "who": "tester", "state": "done"},
                  {"phase": "review", "who": "lead", "state": "start"}]
        self.assertEqual(eot.mode(events), "block")

    def test_blocks_without_roles(self):
        self.assertEqual(eot.mode([{"who": "lead", "state": "start", "phase": "dev"}]), "block")

    def test_a_deleted_file_is_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", tmp], check=True)
            (repo / "old.php").write_text("x"); (repo / "kept.php").write_text("x")
            subprocess.run(["git", "-C", tmp, "add", "."], check=True)
            subprocess.run(["git", "-C", tmp, "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-qm", "x"], check=True)
            (repo / "old.php").unlink(); (repo / "kept.php").write_text("y")
            self.assertEqual(eot.touched_files(repo), ["kept.php"])


class SessionFilesTest(unittest.TestCase):
    def test_reads_edits_of_the_session_and_its_subagents_inside_the_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            transcript = Path(tmp) / "abc.jsonl"
            def use(name, **args):
                return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": args}]}})
            transcript.write_text("\n".join([use("Edit", file_path=str(repo / "api/a.php")), use("Read", file_path=str(repo / "r.php")),
                                             use("Write", file_path="/elsewhere/x.md"), "not json"]))
            (Path(tmp) / "abc" / "subagents").mkdir(parents=True)
            (Path(tmp) / "abc" / "subagents" / "agent-1.jsonl").write_text(use("MultiEdit", file_path=str(repo / "web/b.ts")))
            self.assertEqual(eot.session_files(transcript, repo), {"api/a.php", "web/b.ts"})
            self.assertIsNone(eot.session_files(Path(tmp) / "none.jsonl", repo))


class FailureKindTest(unittest.TestCase):
    def test_environment_messages_are_not_code(self):
        self.assertTrue(eot.environment_failure('service "api" is not running', 1))
        self.assertTrue(eot.environment_failure("required variable GITLAB_AUTH_TOKEN is missing a value", 1))
        self.assertTrue(eot.environment_failure("", 127))
        self.assertFalse(eot.environment_failure("Found 2 errors in src/A.php", 1))

    def test_fingerprint_ignores_numbers(self):
        self.assertEqual(eot.fingerprint(["lint failed in 1.2 s"]), eot.fingerprint(["lint failed in 3.4 s"]))
        self.assertNotEqual(eot.fingerprint(["lint failed"]), eot.fingerprint(["types failed"]))


class HookTest(unittest.TestCase):
    """End to end in a throwaway repository with fake check commands."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "api").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.config = Path(self.tmp.name) / "config.yaml"

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, lint: str, stop_hook_active=False, edited=None, preflight=None) -> dict:
        back = {"paths": ["api/*"], "root": "api", "lint": lint, "onStop": ["lint"]}
        if preflight:
            back["preflight"] = preflight
        self.config.write_text(json.dumps({"name": "acme", "archive": str(Path(self.tmp.name) / "archive"),
                                           "checks": {"back": back}}))
        (self.repo / "api" / "a.php").write_text("<?php\n")
        payload = {"cwd": str(self.repo), "session_id": "s", "stop_hook_active": stop_hook_active}
        if edited is not None:
            transcript = Path(self.tmp.name) / "t.jsonl"
            transcript.write_text("\n".join(json.dumps({"message": {"content": [{"type": "tool_use", "name": "Edit",
                                  "input": {"file_path": str(self.repo / f)}}]}}) for f in edited))
            payload["transcript_path"] = str(transcript)
        out = subprocess.run([sys.executable, str(ROOT / "hooks" / "end_of_turn.py")], text=True, capture_output=True, check=True,
                             input=json.dumps(payload),
                             env={"QUORUM_CONFIG": str(self.config), "PATH": "/usr/bin:/bin"}).stdout
        return json.loads(out) if out.strip() else {}

    def test_failure_blocks_with_the_output(self):
        result = self.hook("echo 'broken {files}' && false")
        self.assertEqual(result.get("decision"), "block")
        self.assertIn("broken a.php", result["reason"])

    def test_red_tests_in_dev_only_warn(self):
        archive = Path(self.tmp.name) / "archive"
        subject = archive / "subjects" / "ACME-1"
        subject.mkdir(parents=True)
        (subject / "journal.jsonl").write_text("\n".join(json.dumps(e) for e in [
            {"phase": "dev", "who": "tester", "state": "start", "agent_id": "t"},
            {"phase": "dev", "who": "tester", "state": "done", "agent_id": "t"}]) + "\n")
        (archive / "sessions").mkdir()
        (archive / "sessions" / "s").write_text("ACME-1")
        result = self.hook("echo 'class not found' && false")
        self.assertNotIn("decision", result)
        self.assertIn("class not found", result["systemMessage"])

    def test_files_another_session_changed_are_not_checked(self):
        self.assertEqual(self.hook("false", edited=[]), {})
        self.assertEqual(self.hook("false", edited=["api/other.php"]), {})
        self.assertEqual(self.hook("false", edited=["api/a.php"]).get("decision"), "block")

    def test_a_broken_environment_only_warns(self):
        result = self.hook("echo 'service \"api\" is not running' && false")
        self.assertNotIn("decision", result)
        self.assertIn("environment, not code", result["systemMessage"])

    def test_a_failed_preflight_skips_the_zone(self):
        result = self.hook("echo broken && false", preflight="echo 'stack serves another checkout' && false")
        self.assertNotIn("decision", result)
        self.assertIn("stack serves another checkout", result["systemMessage"])

    def test_the_same_failure_blocks_once(self):
        self.assertEqual(self.hook("echo 'broken in 1 s' && false").get("decision"), "block")
        again = self.hook("echo 'broken in 2 s' && false")
        self.assertNotIn("decision", again)
        self.assertIn("unchanged", again["systemMessage"])
        self.assertEqual(self.hook("echo 'other' && false").get("decision"), "block")

    def test_success_and_loop_guard_are_silent(self):
        self.assertEqual(self.hook("true"), {})
        self.assertEqual(self.hook("false", stop_hook_active=True), {})


if __name__ == "__main__":
    unittest.main()
