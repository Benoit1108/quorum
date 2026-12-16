import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from guard import evaluate_write, matches  # noqa: E402


class PathGuardTest(unittest.TestCase):
    def test_globs(self):
        self.assertTrue(matches("phpstan.neon", ["**/phpstan*.neon*"]))
        self.assertTrue(matches("api/phpstan-baseline.neon", ["**/*baseline*.neon"]))
        self.assertTrue(matches("api/tests/unit/OrderTest.php", ["**/tests/**"]))
        self.assertTrue(matches("web/src/cart/__tests__/Cart.spec.ts", ["**/*.spec.*"]))
        self.assertFalse(matches("api/src/Order/Order.php", ["**/tests/**", "**/*Test.php"]))
        self.assertFalse(matches("api/src/Testing/Clock.php", ["**/test/**"]))

    def test_nobody_but_the_lead_changes_a_check_configuration(self):
        for role in ("backend", "tester", "reviewer"):
            self.assertIn("configures a check", evaluate_write("api/phpstan.neon.dist", True, role))
        self.assertIsNone(evaluate_write("api/phpstan.neon.dist", True, None))

    def test_only_the_tester_changes_an_existing_test(self):
        self.assertIsNone(evaluate_write("api/tests/unit/OrderTest.php", True, "tester"))
        self.assertIn("the tester owns", evaluate_write("api/tests/unit/OrderTest.php", True, "backend"))
        self.assertIsNone(evaluate_write("web/src/cart/Cart.spec.ts", False, "frontend"))  # a new test file
        self.assertIsNone(evaluate_write("api/src/Order/Order.php", True, "backend"))

    def test_the_configuration_replaces_or_turns_off_the_lists(self):
        self.assertIsNone(evaluate_write("api/phpstan.neon", True, "backend", protected=[]))
        self.assertIsNone(evaluate_write("api/tests/OrderTest.php", True, "backend", tests=[]))
        self.assertIn("configures a check", evaluate_write("tools/rules.xml", True, "backend", protected=["tools/*.xml"]))


class PathGuardHookTest(unittest.TestCase):
    def run_hook(self, agent_type: str, target: str) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / "tests").mkdir()
            (repo / "tests" / "OrderTest.php").write_text("<?php\n")
            config = Path(tmp) / "config.yaml"
            config.write_text(f"name: acme\narchive: {tmp}/archive\naliases: {{team-dev: backend}}\n")
            out = subprocess.run([sys.executable, str(ROOT / "hooks" / "guard_paths.py")], text=True, capture_output=True,
                                 input=json.dumps({"agent_type": agent_type, "cwd": str(repo), "tool_name": "Edit",
                                                   "tool_input": {"file_path": str(repo / target)}}),
                                 env={"QUORUM_CONFIG": str(config), "PATH": "/usr/bin:/bin"}).stdout
            return json.loads(out) if out.strip() else {}

    def test_a_role_is_refused_the_tester_and_the_lead_are_not(self):
        denied = self.run_hook("quorum:backend", "tests/OrderTest.php")
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_hook("team-dev", "tests/OrderTest.php")["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_hook("quorum:tester", "tests/OrderTest.php"), {})
        self.assertEqual(self.run_hook("", "tests/OrderTest.php"), {})
        self.assertEqual(self.run_hook("general-purpose", "tests/OrderTest.php"), {})


if __name__ == "__main__":
    unittest.main()
