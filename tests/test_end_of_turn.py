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
        self.assertTrue(eot.quiet([{"agent_id": "b", "who": "backend", "state": "start"}]))

    def test_quiet_after_the_tester_until_someone_starts(self):
        tester_done = [{"agent_id": "t", "who": "tester", "state": "start"}, {"agent_id": "t", "who": "tester", "state": "done"}]
        self.assertTrue(eot.quiet(tester_done))
        backend = [{"agent_id": "b", "who": "backend", "state": "start"}, {"agent_id": "b", "who": "backend", "state": "done"}]
        self.assertFalse(eot.quiet(tester_done + backend))

    def test_not_quiet_without_roles(self):
        self.assertFalse(eot.quiet([{"who": "lead", "state": "start"}]))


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

    def hook(self, lint: str, stop_hook_active=False) -> dict:
        self.config.write_text(json.dumps({"name": "acme", "archive": str(Path(self.tmp.name) / "archive"),
                                           "checks": {"back": {"paths": ["api/*"], "root": "api", "lint": lint, "onStop": ["lint"]}}}))
        (self.repo / "api" / "a.php").write_text("<?php\n")
        out = subprocess.run([sys.executable, str(ROOT / "hooks" / "end_of_turn.py")], text=True, capture_output=True, check=True,
                             input=json.dumps({"cwd": str(self.repo), "session_id": "s", "stop_hook_active": stop_hook_active}),
                             env={"QUORUM_CONFIG": str(self.config), "PATH": "/usr/bin:/bin"}).stdout
        return json.loads(out) if out.strip() else {}

    def test_failure_blocks_with_the_output(self):
        result = self.hook("echo 'broken {files}' && false")
        self.assertEqual(result.get("decision"), "block")
        self.assertIn("broken a.php", result["reason"])

    def test_success_and_loop_guard_are_silent(self):
        self.assertEqual(self.hook("true"), {})
        self.assertEqual(self.hook("false", stop_hook_active=True), {})


if __name__ == "__main__":
    unittest.main()
