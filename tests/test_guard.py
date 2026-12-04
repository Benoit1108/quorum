import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import forge  # noqa: E402
from guard import Context, evaluate  # noqa: E402

PROTECTED = ["main", "release", "develop-ui"]

# expected, command, context overrides
CASES = [
    ("ok", "git status", {}),
    ("ok", "git stash", {"forbid": ["stash-untracked"]}),
    ("deny", "git stash -u", {"forbid": ["stash-untracked"]}),
    ("deny", "git stash push --include-untracked -m x", {"forbid": ["stash-untracked"]}),
    ("ok", "git stash -u", {}),
    ("ok", 'git commit -m "refuse git stash -u and push --force"', {"forbid": ["stash-untracked"]}),
    ("deny", "git push -f origin feature/x", {}),
    ("ok", "git push --force-with-lease origin feature/x", {}),
    ("deny", "git push origin main", {}),
    ("deny", "git push origin HEAD:release", {}),
    ("deny", "git push origin develop-ui", {}),
    ("ok", "git push origin feature/ACME-1-x", {}),
    ("ok", "git push -u origin feature/x && python3 forge_cli.py mr-create --target release", {}),
    ("deny", "python3 forge_cli.py mr-create --target feature/x; git push origin release", {}),
    ("deny", "git fetch && git push origin HEAD:main", {}),
    ("deny", "git push", {"branch": "main"}),
    ("deny", 'git commit -m "x"', {"branch": "release"}),
    ("ok", 'git commit -m "x"', {"branch": "feature/x"}),
    ("ok", 'git rebase --exec "git commit --amend --no-edit --reset-author" origin/main', {"branch": "feature/x"}),
    ("deny", "git commit --amend --no-edit", {"rebase_in_progress": True}),
    ("ok", "git commit --amend --no-edit", {}),
    ("deny", 'git commit -m "x\n\nCo-Authored-By: a <b@c>"', {}),
    ("ok", 'git commit -m "docs: forbid the Co-Authored-By trailer in roles"', {}),
    ("deny", 'glab mr create --title x --description "- a\n\nGenerated with [Claude Code](https://claude.com)"', {}),
    ("ok", 'git commit -m "x\n\nCo-Authored-By: a <b@c>"', {"forbid_attribution": False}),
    ("deny", 'git commit -m "feat: x"', {"agent_type": "quorum:backend"}),
    ("deny", "gh pr create --fill", {"agent_type": "quorum:shipper"}),
    ("ok", "git diff --stat", {"agent_type": "quorum:reviewer"}),
    ("ok", 'git commit -m "feat: x"', {"agent_type": "general-purpose"}),
    ("deny", "git push origin feature/x", {"agent_type": "team-backend", "is_role": True}),
]


class GuardTest(unittest.TestCase):
    def test_cases(self):
        for expected, command, overrides in CASES:
            with self.subTest(command=command, **{k: str(v) for k, v in overrides.items()}):
                ctx = Context(**{"branch": "feature/x", "protected": PROTECTED, **overrides})
                result = "deny" if evaluate(command, ctx) else "ok"
                self.assertEqual(result, expected)

    def test_attribution_in_a_message_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "msg").write_text("feat: x\n\nCo-Authored-By: a <b@c>\n")
            self.assertIsNotNone(evaluate("git commit -F msg", Context(cwd=Path(tmp))))
            Path(tmp, "msg").write_text("feat: x\n")
            self.assertIsNone(evaluate("git commit -F msg", Context(cwd=Path(tmp))))


class ProtectedBranchesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_list_in_the_configuration_wins(self):
        self.assertEqual(forge.protected_branches({"forge": {"protectedBranches": ["trunk"]}}, self.cache), ["trunk"])

    def test_api_result_is_cached_one_day(self):
        calls = []
        fetch = lambda forge_: calls.append(1) or ["main", "release"]  # noqa: E731
        data = {"forge": {"kind": "gitlab", "project": "acme/platform", "protectedBranches": "api"}}
        self.assertEqual(forge.protected_branches(data, self.cache, fetch, clock=lambda: 1000), ["main", "release"])
        self.assertEqual(forge.protected_branches(data, self.cache, fetch, clock=lambda: 2000), ["main", "release"])
        self.assertEqual(len(calls), 1)
        forge.protected_branches(data, self.cache, fetch, clock=lambda: 1000 + forge.CACHE_SECONDS + 1)
        self.assertEqual(len(calls), 2)

    def test_failed_call_falls_back_to_stale_cache_then_default(self):
        data = {"forge": {"kind": "github", "project": "acme/platform"}}
        self.assertEqual(forge.protected_branches(data, self.cache, lambda f: None), forge.FALLBACK)
        (self.cache / "protected-branches.json").write_text(json.dumps({"at": time.time() - 10 * 86400, "branches": ["trunk"]}))
        self.assertEqual(forge.protected_branches(data, self.cache, lambda f: None), ["trunk"])


if __name__ == "__main__":
    unittest.main()


class EmptyProtectionTest(unittest.TestCase):
    def test_a_forge_that_protects_nothing_is_not_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = {"forge": {"kind": "github", "project": "acme/solo", "protectedBranches": "api"}}
            self.assertEqual(forge.protected_branches(data, Path(tmp), lambda f: []), [])
            self.assertIsNone(evaluate('git commit -m "feat: x"', Context(branch="main", protected=[])))
