import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class DoctorTest(unittest.TestCase):
    def run_doctor(self, config_text: str | None, prepare=None):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            subprocess.run(["git", "init", "-q", str(base / "repo")], check=True)
            (base / "repo" / "docs").mkdir()
            env = {"PATH": "/usr/bin:/bin", "HOME": str(base)}
            if prepare:
                prepare(base)
            if config_text is not None:
                (base / "config.yaml").write_text(config_text.replace("ARCHIVE", str(base / "archive")))
                env["QUORUM_CONFIG"] = str(base / "config.yaml")
            return subprocess.run([sys.executable, str(ROOT / "scripts" / "doctor.py"), "--cwd", str(base / "repo")],
                                  capture_output=True, text=True, env=env)

    def test_a_minimal_valid_project_passes(self):
        result = self.run_doctor("schema: 1\nname: acme\narchive: ARCHIVE\nowner: {language: en}\n"
                                 "forge: {kind: github, project: acme/platform, protectedBranches: [main]}\n"
                                 "tracker: {kind: none}\nchecks: {back: {paths: ['api/*'], test: 'true'}}\n"
                                 "knowledge: {guides: [docs]}\nnotify: {desktop: false}\n")
        # The forge login lives in the real HOME, which the test isolates: that line is not judged here.
        failures = [line for line in result.stdout.splitlines() if line.startswith("✗") and "forge:" not in line]
        self.assertEqual(failures, [], result.stdout)

    def test_a_zone_root_that_does_not_exist_is_reported_not_a_crash(self):
        result = self.run_doctor("schema: 1\nname: acme\narchive: ARCHIVE\nowner: {language: en}\n"
                                 "forge: {kind: github, project: acme/platform, protectedBranches: [main]}\n"
                                 "tracker: {kind: none}\nchecks: {back: {root: api, paths: ['api/*'], test: 'true', preflight: 'true'}}\n")
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("✗ checks.back.root: api", result.stdout)

    def test_no_configuration_says_what_to_create(self):
        result = self.run_doctor(None)
        self.assertEqual(result.returncode, 1)
        self.assertIn("projects.yaml", result.stdout)

    def test_invalid_configuration_is_reported(self):
        result = self.run_doctor("schema: 1\nname: acme\narchive: ARCHIVE\nowner: {language: en}\n"
                                 "forge: {kind: bitbucket, project: x}\ntracker: {kind: none}\nchecks: {back: {paths: ['*']}}\n")
        self.assertIn("does not match the schema", result.stdout)

    def test_epics_need_a_trusted_project_and_the_background_rule(self):
        config = ("schema: 1\nname: acme\narchive: ARCHIVE\nowner: {language: en}\n"
                  "forge: {kind: github, project: acme/platform, protectedBranches: [main]}\n"
                  "tracker: {kind: none}\nchecks: {back: {paths: ['api/*'], test: 'true'}}\nnotify: {desktop: false}\n")
        result = self.run_doctor(config)
        self.assertIn("! epics: this project was never trusted", result.stdout)
        self.assertIn('add "Bash(claude --bg:*)"', result.stdout)

    def test_epics_ready(self):
        config = ("schema: 1\nname: acme\narchive: ARCHIVE\nowner: {language: en}\n"
                  "forge: {kind: github, project: acme/platform, protectedBranches: [main]}\n"
                  "tracker: {kind: none}\nchecks: {back: {paths: ['api/*'], test: 'true'}}\nnotify: {desktop: false}\n")
        def prepare(base):
            (base / ".claude").mkdir()
            (base / ".claude" / "settings.json").write_text('{"permissions": {"allow": ["Bash(claude --bg:*)"]}}')
            (base / ".claude.json").write_text(json.dumps({"projects": {str(base / "repo"): {"hasTrustDialogAccepted": True}}}))
        result = self.run_doctor(config, prepare)
        self.assertIn("✓ epics: project trusted", result.stdout)
        self.assertIn("✓ epics: the lead may start ticket sessions", result.stdout)
        self.assertIn('! epics: a ticket session may stop on a permission prompt', result.stdout)
        self.assertIn('"Bash(gh pr create:*)"', result.stdout)
        self.assertIn("! epics: each ticket session makes a worktree", result.stdout)
        def ship(base):
            prepare(base)
            (base / ".claude" / "settings.json").write_text('{"permissions": {"allow": ["Bash(claude --bg:*)", "Bash(git:*)", "Bash(gh pr create:*)"]}}')
            (base / "repo" / ".git" / "info").mkdir(parents=True, exist_ok=True)
            (base / "repo" / ".git" / "info" / "exclude").write_text(".claude/worktrees/\n")
        result = self.run_doctor(config, ship)
        self.assertIn("✓ epics: ticket sessions may push and open their merge request", result.stdout)
        self.assertIn("✓ epics: ticket worktrees (.claude/worktrees/) are ignored by git", result.stdout)

    def test_ticket_sessions_in_the_main_checkout_need_the_isolation_lifted(self):
        config = ("schema: 1\nname: acme\narchive: ARCHIVE\nowner: {language: en}\n"
                  "forge: {kind: github, project: acme/platform, protectedBranches: [main]}\nworkflow: {ticketSessions: checkout}\n"
                  "tracker: {kind: none}\nchecks: {back: {paths: ['api/*'], test: 'true'}}\nnotify: {desktop: false}\n")
        self.assertIn("✗ epics: ticket sessions work in the main checkout", self.run_doctor(config).stdout)
        def prepare(base):
            (base / "repo" / ".claude").mkdir(parents=True)
            (base / "repo" / ".claude" / "settings.local.json").write_text('{"worktree": {"bgIsolation": "none"}}')
        self.assertIn("✓ epics: ticket sessions may write in the main checkout", self.run_doctor(config, prepare).stdout)


if __name__ == "__main__":
    unittest.main()
