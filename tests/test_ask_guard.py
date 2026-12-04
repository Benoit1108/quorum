import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ("schema: 1\nname: acme\nowner: {language: en}\nforge: {kind: github, project: acme/platform}\n"
          "tracker: {kind: none}\nchecks: {back: {paths: ['api/*'], test: 'true'}}\n")


class AskGuardTest(unittest.TestCase):
    def run_hook(self, kind: str | None, configured: bool = True) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            env = {"PATH": "/usr/bin:/bin", "HOME": tmp}
            if configured:
                (Path(tmp) / "config.yaml").write_text(CONFIG)
                env["QUORUM_CONFIG"] = str(Path(tmp) / "config.yaml")
            if kind:
                env["CLAUDE_CODE_SESSION_KIND"] = kind
            for name in ("QUORUM_PYLIB",):
                if name in os.environ:
                    env[name] = os.environ[name]
            out = subprocess.run([sys.executable, str(ROOT / "hooks" / "ask_guard.py")], text=True, capture_output=True,
                                 input=json.dumps({"cwd": tmp, "tool_name": "AskUserQuestion"}), env=env, check=True).stdout
            return json.loads(out) if out.strip() else {}

    def test_a_background_session_of_a_configured_project_may_not_ask(self):
        decision = self.run_hook("bg")["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("question.md", decision["permissionDecisionReason"])

    def test_an_interactive_session_or_another_project_asks_freely(self):
        self.assertEqual(self.run_hook(None), {})
        self.assertEqual(self.run_hook("bg", configured=False), {})


if __name__ == "__main__":
    unittest.main()
