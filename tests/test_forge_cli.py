import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import forge_cli as F  # noqa: E402

import re  # noqa: E402

# Endpoints and commands that publish, approve, merge or resolve: none may ever be called.
FORBIDDEN = re.compile(r"publish|/approve|mr approve|mr merge|/merge\b|pr merge|submitPullRequestReview|resolveReviewThread")


class FakeRunner:
    """Answers by matching a fragment of the command line; records every call."""

    def __init__(self, answers: dict):
        self.answers, self.calls = answers, []

    def __call__(self, args, env, stdin):
        line = " ".join(map(str, args))
        self.calls.append((line, stdin))
        for fragment, answer in self.answers.items():
            if fragment in line:
                return answer if isinstance(answer, str) else json.dumps(answer)
        raise AssertionError(f"unexpected call: {line}")


class GitLabTest(unittest.TestCase):
    MR = {"iid": 7, "source_branch": "feature/x", "target_branch": "main", "title": "Add x", "draft": False,
          "web_url": "https://gitlab.example.org/acme/platform/-/merge_requests/7", "author": {"username": "dev"}, "state": "opened",
          "head_pipeline": {"id": 99, "status": "failed"}, "detailed_merge_status": "not_approved", "has_conflicts": False,
          "reviewers": [{"username": "rev"}], "diff_refs": {"base_sha": "b", "start_sha": "s", "head_sha": "h"}}

    def test_a_numeric_project_id_is_resolved_for_glab_repo_option(self):
        run = FakeRunner({"api projects/4242": {"path_with_namespace": "acme/platform"}, "mr create": "https://x/-/merge_requests/8"})
        F.GitLab("4242", run=run).mr_create("feature/x", "release", "Add x", "body", [], False)
        create = next(line for line, _ in run.calls if "mr create" in line)
        self.assertIn("-R acme/platform", create)

    def test_paginated_output_is_flattened(self):
        self.assertEqual(F.json_documents('[{"a":1}]\n[{"a":2}]'), [{"a": 1}, {"a": 2}])

    def test_project_path_is_url_encoded(self):
        run = FakeRunner({"protected_branches": [{"name": "main"}, {"name": "release"}]})
        self.assertEqual(F.GitLab("acme/platform", run=run).protected(), ["main", "release"])
        self.assertIn("projects/acme%2Fplatform/protected_branches", run.calls[0][0])

    def test_mr_is_normalised(self):
        run = FakeRunner({"/approvals": {"approvals_required": 1, "approvals_left": 1, "approved_by": []},
                          "merge_requests/7": self.MR})
        mr = F.GitLab("acme/platform", run=run).mr(7)
        self.assertEqual((mr["number"], mr["target"], mr["pipeline"]["status"], mr["approvals"]["left"]), (7, "main", "failed", 1))

    def test_pipeline_walks_child_pipelines(self):
        run = FakeRunner({"merge_requests/7": self.MR, "pipelines/99/jobs": [{"id": 1, "name": "route", "stage": "s", "status": "success", "web_url": "u"}],
                          "pipelines/99/bridges": [{"downstream_pipeline": {"id": 100}}],
                          "pipelines/100/jobs": [{"id": 2, "name": "unit", "stage": "test", "status": "failed", "allow_failure": False, "web_url": "u"}],
                          "pipelines/100/bridges": [], "pipelines/99": {"status": "failed", "web_url": "u"}})
        pipeline = F.GitLab("acme/platform", run=run).pipeline(mr=7)
        self.assertEqual([(j["name"], j["pipeline"]) for j in pipeline["jobs"]], [("route", 99), ("unit", 100)])

    def test_threads_keep_only_resolvable_human_discussions(self):
        discussions = [
            {"id": "d1", "notes": [{"system": False, "resolvable": True, "resolved": False, "author": {"username": "rev"}, "body": "why?",
                                    "created_at": "t", "position": {"new_path": "a.php", "new_line": 3}}]},
            {"id": "d2", "notes": [{"system": True, "resolvable": False, "author": {"username": "bot"}, "body": "changed", "created_at": "t"}]},
            {"id": "d3", "notes": [{"system": False, "resolvable": True, "resolved": True, "author": {"username": "rev"}, "body": "ok", "created_at": "t"}]},
        ]
        run = FakeRunner({"discussions": discussions})
        threads = F.GitLab("acme/platform", run=run).threads(7, unresolved=True)
        self.assertEqual([(t["id"], t["path"], t["line"]) for t in threads], [("d1", "a.php", 3)])

    def test_draft_reply_and_line_comment_stay_drafts(self):
        run = FakeRunner({"draft_notes": {"id": 5}, "/approvals": {}, "merge_requests/7": self.MR})
        gitlab = F.GitLab("acme/platform", run=run)
        gitlab.draft(7, "done in abc123", reply_to="d1", resolve=True)
        gitlab.draft(7, "suggestion", path="a.php", line=3)
        posts = [json.loads(stdin) for line, stdin in run.calls if "draft_notes" in line]
        self.assertEqual(posts[0], {"note": "done in abc123", "in_reply_to_discussion_id": "d1", "resolve_discussion": True})
        self.assertEqual(posts[1]["position"]["head_sha"], "h")
        gitlab.draft(7, "on a removed line", path="a.php", line=9, side="old")
        last = [json.loads(stdin) for line, stdin in run.calls if "draft_notes" in line][-1]
        self.assertEqual((last["position"].get("old_line"), last["position"].get("new_line")), (9, None))
        self.assertFalse([line for line, _ in run.calls if FORBIDDEN.search(line)])


class GitHubTest(unittest.TestCase):
    def test_draft_goes_into_a_pending_review_never_submitted(self):
        run = FakeRunner({"reviews(states:PENDING": {"data": {"repository": {"pullRequest": {"id": "PR1", "reviews": {"nodes": []}}}}},
                          "addPullRequestReview(": {"data": {"addPullRequestReview": {"pullRequestReview": {"id": "R1"}}}},
                          "addPullRequestReviewThread(": {"data": {"addPullRequestReviewThread": {"thread": {"id": "T1"}}}}})
        result = F.GitHub("acme/platform", run=run).draft(3, "suggestion", path="a.py", line=4)
        self.assertEqual(result, {"id": "T1", "draft": True})
        self.assertFalse([line for line, _ in run.calls if FORBIDDEN.search(line)])
        self.assertFalse(any("event" in line for line, _ in run.calls), "a review with an event would be submitted")

    def test_general_remark_goes_into_the_pending_review_body(self):
        run = FakeRunner({"reviews(states:PENDING": {"data": {"repository": {"pullRequest": {"id": "PR1", "reviews": {"nodes": [
                              {"id": "R1", "body": "first", "viewerDidAuthor": True, "comments": {"nodes": []}}]}}}}},
                          "updatePullRequestReview(": {"data": {"updatePullRequestReview": {"clientMutationId": None}}}})
        F.GitHub("acme/platform", run=run).draft(3, "general")
        update = next(line for line, _ in run.calls if "updatePullRequestReview" in line)
        self.assertIn("body=first\n\ngeneral", update)
        self.assertFalse([line for line, _ in run.calls if FORBIDDEN.search(line)])

    def test_mrs_filter_mine(self):
        pulls = [{"number": 1, "head": {"ref": "a"}, "base": {"ref": "main"}, "title": "t", "html_url": "u", "user": {"login": "me"}, "state": "open"},
                 {"number": 2, "head": {"ref": "b"}, "base": {"ref": "main"}, "title": "t", "html_url": "u", "user": {"login": "other"}, "state": "open"}]
        run = FakeRunner({"pulls?state=open": pulls, "gh api user": {"login": "me"}})
        self.assertEqual([p["number"] for p in F.GitHub("acme/platform", run=run).mrs(mine=True)], [1])


class AdapterTest(unittest.TestCase):
    def test_unknown_forge(self):
        with self.assertRaises(F.ForgeError):
            F.adapter({"kind": "bitbucket", "project": "x"})


if __name__ == "__main__":
    unittest.main()
