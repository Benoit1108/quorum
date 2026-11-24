import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import rules_sync  # noqa: E402
from verify_knowledge import Checker  # noqa: E402


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class RulesSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.source, self.target = base / "pack-rules", base / "repo" / ".claude" / "rules" / "quorum"
        self.source.mkdir()
        (self.source / "module-a.md").write_text("---\npaths: [a/**]\n---\nA\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_copies_then_updates_then_removes_only_what_it_installed(self):
        self.assertEqual(rules_sync.apply([self.source], self.target), (1, 0))
        self.assertFalse((self.target / "module-a.md").is_symlink())
        self.assertEqual(rules_sync.apply([self.source], self.target), (0, 0))
        (self.source / "module-a.md").write_text("changed\n")
        self.assertEqual(rules_sync.plan([self.source], self.target)[0], {self.target / "module-a.md": self.source / "module-a.md"})
        (self.target / "mine.md").write_text("written by hand\n")
        (self.source / "module-a.md").unlink()
        self.assertEqual(rules_sync.apply([self.source], self.target), (0, 1))
        self.assertTrue((self.target / "mine.md").exists(), "a rule this script did not install is never removed")


class VerifyKnowledgeTest(unittest.TestCase):
    def test_paths_lines_aliases_and_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo, guides = base / "repo", base / "guides"
            (repo / "api" / "src").mkdir(parents=True)
            (repo / "api" / "src" / "Upload.php").write_text("<?php\n" * 10)
            git(repo, "init", "-q"); git(repo, "add", "."); git(repo, "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-qm", "x")
            (guides / "modules").mkdir(parents=True)
            (guides / "modules" / "upload.md").write_text("x")
            guide = guides / "back.md"
            guide.write_text("`api/src/Upload.php:4` `src/Upload.php:40` `api/src/Gone.php` `modules/upload.md` "
                             "`.team/guides/modules/upload.md` `https://app.example.org/api/src/Gone.php`\n")
            checker = Checker(repo, "HEAD", [guides], {"prefixes": ["api"], "aliases": {".team/guides/": str(guides) + "/"}})
            checked, problems = checker.check(guide)
            self.assertEqual(checked, 5)
            self.assertEqual(sorted(p.split()[-1] for p in problems), ["api/src/Gone.php", "src/Upload.php:40"])


if __name__ == "__main__":
    unittest.main()
