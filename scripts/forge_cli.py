#!/usr/bin/env python3
"""One interface to the forge, GitLab or GitHub, for the skills and the lead.

  forge_cli.py whoami
  forge_cli.py protected
  forge_cli.py mrs [--mine] [--source BRANCH] [--reviewer-me] [--state opened|merged] [--limit N]
  forge_cli.py mr NUMBER
  forge_cli.py diff NUMBER
  forge_cli.py pipeline (--mr NUMBER | --branch BRANCH)
  forge_cli.py log JOB_ID [--tail N]
  forge_cli.py threads NUMBER [--unresolved]
  forge_cli.py drafts NUMBER
  forge_cli.py draft NUMBER --body-file F [--path P --line L [--side old|new]] [--reply-to THREAD] [--resolve]
  forge_cli.py draft-delete NUMBER DRAFT_ID
  forge_cli.py mr-create --source B --target T --title T --body-file F [--reviewer U ...] [--draft] [--assignee-me]
  forge_cli.py mr-retarget NUMBER --target T
  forge_cli.py repo                  {"path": "group/project"}: what `glab -R` / `gh -R` take

Output: JSON, normalised the same way for both forges (see the dataclasses' docs below). The forge
comes from the project configuration (`forge.kind`, `forge.project`, `forge.host`).

**Never publishes a review**: drafts stay drafts (GitLab draft notes, GitHub pending review); no
command approves, merges, resolves a thread directly or publishes. `mr-create` and `mr-retarget`
write: the lead runs them after the user's go.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable
from urllib.parse import quote

Runner = Callable[[list, dict | None, str | None], str]


def default_runner(args: list, env: dict | None, stdin: str | None) -> str:
    result = subprocess.run(args, capture_output=True, text=True, env=env, input=stdin, timeout=120)
    if result.returncode != 0:
        raise ForgeError(f"{' '.join(args[:3])}…: {result.stderr.strip()[:500]}")
    return result.stdout


class ForgeError(Exception):
    pass


def json_documents(text: str) -> list:
    """Paginated CLI output is several JSON documents in a row: flatten them into one list."""
    decoder, items, i = json.JSONDecoder(), [], 0
    while i < len(text):
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            break
        doc, i = decoder.raw_decode(text, i)
        items.extend(doc if isinstance(doc, list) else [doc])
    return items


class GitLab:
    """GitLab through `glab api` (host from GITLAB_HOST when the configuration names one)."""

    def __init__(self, project: str, host: str | None = None, run: Runner = default_runner):
        self.project, self.base, self.run = project, f"projects/{quote(project, safe='')}", run
        self.env = {**os.environ, "GITLAB_HOST": host} if host else None

    def api(self, path: str, *extra: str, paginate: bool = False, stdin: str | None = None):
        args = ["glab", "api", path, *extra] + (["--paginate"] if paginate else [])
        out = self.run(args, self.env, stdin)
        return json_documents(out) if paginate else (json.loads(out) if out.strip() else None)

    @property
    def repo(self) -> str:
        """`glab -R` wants `group/project`: a numeric project id is resolved once through the API."""
        if self.project.isdigit():
            self.project = self.api(self.base)["path_with_namespace"]
        return self.project

    def whoami(self) -> dict:
        user = self.api("user")
        return {"username": user["username"], "name": user.get("name", "")}

    def protected(self) -> list:
        return sorted(b["name"] for b in self.api(f"{self.base}/protected_branches?per_page=100", paginate=True))

    @staticmethod
    def _mr(m: dict) -> dict:
        return {"number": m["iid"], "source": m["source_branch"], "target": m["target_branch"], "title": m["title"],
                "draft": m.get("draft", False), "url": m["web_url"], "author": m["author"]["username"], "state": m["state"],
                "reviewers": [r["username"] for r in m.get("reviewers", [])]}

    def mrs(self, mine=False, source=None, reviewer_me=False, state="opened", limit=None) -> list:
        query = f"state={state}&per_page={min(limit or 100, 100)}" + ("&order_by=updated_at" if state == "merged" else "")
        if mine or reviewer_me:
            me = self.whoami()["username"]
            query += f"&author_username={me}" if mine else f"&reviewer_username={me}"
        if source:
            query += f"&source_branch={quote(source, safe='')}"
        found = [self._mr(m) for m in self.api(f"{self.base}/merge_requests?{query}", paginate=not limit)]
        return found[:limit] if limit else found

    def mr(self, number: int) -> dict:
        m = self.api(f"{self.base}/merge_requests/{number}")
        approvals = self.api(f"{self.base}/merge_requests/{number}/approvals")
        pipeline = m.get("head_pipeline") or {}
        return {**self._mr(m), "description": m.get("description") or "",
                "pipeline": {"id": pipeline.get("id"), "status": pipeline.get("status")},
                "mergeable": m.get("detailed_merge_status"), "conflicts": m.get("has_conflicts", False),
                "approvals": {"required": approvals.get("approvals_required", 0), "left": approvals.get("approvals_left", 0),
                              "by": [a["user"]["username"] for a in approvals.get("approved_by", [])]},
                "diffRefs": m.get("diff_refs") or {}}

    def diff(self, number: int) -> str:
        return self.run(["glab", "mr", "diff", str(number), "--raw", "-R", self.repo], self.env, None)

    def _jobs(self, pipeline_id: int, depth=0) -> list:
        jobs = [{"id": j["id"], "name": j["name"], "stage": j["stage"], "status": j["status"],
                 "allowFailure": j.get("allow_failure", False), "url": j["web_url"], "pipeline": pipeline_id}
                for j in self.api(f"{self.base}/pipelines/{pipeline_id}/jobs?per_page=100", paginate=True)]
        if depth < 3:
            for bridge in self.api(f"{self.base}/pipelines/{pipeline_id}/bridges?per_page=100", paginate=True):
                child = (bridge.get("downstream_pipeline") or {}).get("id")
                if child:
                    jobs += self._jobs(child, depth + 1)
        return jobs

    def pipeline(self, mr=None, branch=None) -> dict:
        if mr:
            pid = (self.api(f"{self.base}/merge_requests/{mr}").get("head_pipeline") or {}).get("id")
        else:
            found = self.api(f"{self.base}/pipelines?ref={quote(branch, safe='')}&per_page=1")
            pid = found[0]["id"] if found else None
        if not pid:
            return {"id": None, "status": None, "jobs": []}
        head = self.api(f"{self.base}/pipelines/{pid}")
        return {"id": pid, "status": head["status"], "url": head.get("web_url"), "jobs": self._jobs(pid)}

    def log(self, job_id: int, tail: int) -> str:
        text = self.run(["glab", "api", f"{self.base}/jobs/{job_id}/trace"], self.env, None)
        return "\n".join(text.splitlines()[-tail:])

    def threads(self, number: int, unresolved=False) -> list:
        out = []
        for d in self.api(f"{self.base}/merge_requests/{number}/discussions?per_page=100", paginate=True):
            notes = [n for n in d.get("notes", []) if not n.get("system")]
            if not notes or not notes[0].get("resolvable"):
                continue
            resolved = all(n.get("resolved") for n in notes if n.get("resolvable"))
            if unresolved and resolved:
                continue
            position = notes[0].get("position") or {}
            out.append({"id": d["id"], "resolved": resolved, "path": position.get("new_path") or position.get("old_path"),
                        "line": position.get("new_line") or position.get("old_line"),
                        "notes": [{"author": n["author"]["username"], "body": n["body"], "at": n["created_at"]} for n in notes]})
        return out

    def drafts(self, number: int) -> list:
        return [{"id": d["id"], "body": d["note"], "replyTo": d.get("discussion_id"),
                 "path": (d.get("position") or {}).get("new_path")}
                for d in self.api(f"{self.base}/merge_requests/{number}/draft_notes")]

    def draft(self, number: int, body: str, path=None, line=None, reply_to=None, resolve=False, side="new") -> dict:
        """A draft note: a reply, a line comment (new or old side of the diff), or a general remark."""
        payload: dict = {"note": body}
        if reply_to:
            payload["in_reply_to_discussion_id"] = reply_to
            payload["resolve_discussion"] = resolve
        elif path and line:
            refs = self.mr(number)["diffRefs"]
            payload["position"] = {"position_type": "text", "base_sha": refs.get("base_sha"), "start_sha": refs.get("start_sha"),
                                   "head_sha": refs.get("head_sha"), "new_path": path, "old_path": path,
                                   ("old_line" if side == "old" else "new_line"): int(line)}
        created = self.api(f"{self.base}/merge_requests/{number}/draft_notes", "--method", "POST",
                           "-H", "Content-Type: application/json", "--input", "-", stdin=json.dumps(payload))
        return {"id": created["id"], "draft": True}

    def draft_delete(self, number: int, draft_id: str) -> dict:
        self.run(["glab", "api", "--method", "DELETE", f"{self.base}/merge_requests/{number}/draft_notes/{draft_id}"], self.env, None)
        return {"deleted": draft_id}

    def mr_create(self, source, target, title, body, reviewers, draft, assignee_me=False) -> dict:
        args = ["glab", "mr", "create", "-R", self.repo, "--source-branch", source, "--target-branch", target,
                "--title", title, "--description", body, "--yes"] + (["--draft"] if draft else []) + (["--assignee", "@me"] if assignee_me else [])
        for user in reviewers:
            args += ["--reviewer", user]
        out = self.run(args, self.env, None)
        return {"created": True, "output": out.strip().splitlines()[-1] if out.strip() else ""}

    def mr_retarget(self, number: int, target: str) -> dict:
        self.run(["glab", "mr", "update", str(number), "-R", self.repo, "--target-branch", target], self.env, None)
        return {"number": number, "target": target}


class GitHub:
    """GitHub through `gh api` (REST and GraphQL). `project` is `owner/repo`."""

    def __init__(self, project: str, host: str | None = None, run: Runner = default_runner):
        self.project, self.run = project, run
        self.owner, self.repo = project.split("/", 1)
        self.env = {**os.environ, "GH_HOST": host} if host else None

    def api(self, path: str, *extra: str, paginate: bool = False, stdin: str | None = None):
        args = ["gh", "api", path, *extra] + (["--paginate"] if paginate else [])
        out = self.run(args, self.env, stdin)
        return json_documents(out) if paginate else (json.loads(out) if out.strip() else None)

    def graphql(self, query: str, **variables) -> dict:
        args = ["gh", "api", "graphql", "-f", f"query={query}"]
        for name, value in variables.items():
            args += ["-F" if isinstance(value, int) else "-f", f"{name}={value}"]
        return json.loads(self.run(args, self.env, None))["data"]

    def whoami(self) -> dict:
        user = self.api("user")
        return {"username": user["login"], "name": user.get("name") or ""}

    def protected(self) -> list:
        return sorted(b["name"] for b in self.api(f"repos/{self.project}/branches?protected=true&per_page=100", paginate=True))

    @staticmethod
    def _mr(p: dict) -> dict:
        return {"number": p["number"], "source": p["head"]["ref"], "target": p["base"]["ref"], "title": p["title"],
                "draft": p.get("draft", False), "url": p["html_url"], "author": p["user"]["login"],
                "state": "merged" if p.get("merged_at") else p["state"],
                "reviewers": [r["login"] for r in p.get("requested_reviewers", [])]}

    def mrs(self, mine=False, source=None, reviewer_me=False, state="opened", limit=None) -> list:
        gh_state = "open" if state == "opened" else "closed"
        pulls = [self._mr(p) | {"_reviewers": [r["login"] for r in p.get("requested_reviewers", [])]}
                 for p in self.api(f"repos/{self.project}/pulls?state={gh_state}&per_page={min(limit or 100, 100)}", paginate=not limit)]
        if state == "merged":
            pulls = [p for p in pulls if p["state"] == "merged"]
        me = self.whoami()["username"] if (mine or reviewer_me) else None
        out = []
        for p in pulls:
            if (mine and p["author"] != me) or (reviewer_me and me not in p["_reviewers"]) or (source and p["source"] != source):
                continue
            out.append({k: v for k, v in p.items() if k != "_reviewers"})
        return out[:limit] if limit else out

    def mr(self, number: int) -> dict:
        p = self.api(f"repos/{self.project}/pulls/{number}")
        reviews = self.api(f"repos/{self.project}/pulls/{number}/reviews?per_page=100", paginate=True)
        runs = self.api(f"repos/{self.project}/commits/{p['head']['sha']}/check-runs?per_page=100")
        statuses = [r.get("conclusion") or r.get("status") for r in (runs or {}).get("check_runs", [])]
        status = "failed" if "failure" in statuses else "running" if any(s in ("queued", "in_progress") for s in statuses) \
            else "success" if statuses else None
        return {**self._mr(p), "description": p.get("body") or "", "pipeline": {"id": p["head"]["sha"], "status": status},
                "mergeable": p.get("mergeable_state"), "conflicts": p.get("mergeable_state") == "dirty",
                "approvals": {"required": None, "left": None,
                              "by": sorted({r["user"]["login"] for r in reviews if r.get("state") == "APPROVED"})},
                "diffRefs": {"head_sha": p["head"]["sha"], "base_sha": p["base"]["sha"]}}

    def diff(self, number: int) -> str:
        return self.run(["gh", "pr", "diff", str(number), "-R", self.project], self.env, None)

    def pipeline(self, mr=None, branch=None) -> dict:
        sha = self.api(f"repos/{self.project}/pulls/{mr}")["head"]["sha"] if mr else \
            self.api(f"repos/{self.project}/commits/{quote(branch, safe='')}")["sha"]
        runs = self.api(f"repos/{self.project}/actions/runs?head_sha={sha}&per_page=20") or {}
        jobs, statuses = [], []
        for run in runs.get("workflow_runs", []):
            statuses.append(run.get("conclusion") or run.get("status"))
            for j in (self.api(f"repos/{self.project}/actions/runs/{run['id']}/jobs?per_page=100") or {}).get("jobs", []):
                jobs.append({"id": j["id"], "name": j["name"], "stage": run["name"], "status": j.get("conclusion") or j["status"],
                             "allowFailure": False, "url": j["html_url"], "pipeline": run["id"]})
        status = "failed" if "failure" in statuses else "running" if any(s in ("queued", "in_progress") for s in statuses) \
            else "success" if statuses else None
        return {"id": sha, "status": status, "url": None, "jobs": jobs}

    def log(self, job_id: int, tail: int) -> str:
        text = self.run(["gh", "api", f"repos/{self.project}/actions/jobs/{job_id}/logs"], self.env, None)
        return "\n".join(text.splitlines()[-tail:])

    THREADS = """query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo){pullRequest(number:$number){
      reviewThreads(first:100){nodes{id isResolved path line comments(first:50){nodes{author{login} body createdAt}}}}}}}"""

    def threads(self, number: int, unresolved=False) -> list:
        data = self.graphql(self.THREADS, owner=self.owner, repo=self.repo, number=int(number))
        out = []
        for t in data["repository"]["pullRequest"]["reviewThreads"]["nodes"]:
            if unresolved and t["isResolved"]:
                continue
            out.append({"id": t["id"], "resolved": t["isResolved"], "path": t["path"], "line": t["line"],
                        "notes": [{"author": (c["author"] or {}).get("login", ""), "body": c["body"], "at": c["createdAt"]}
                                  for c in t["comments"]["nodes"]]})
        return out

    PENDING = """query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo){pullRequest(number:$number){
      id reviews(states:PENDING,first:5){nodes{id body viewerDidAuthor comments(first:100){nodes{id body path}}}}}}}"""

    def _pending(self, number: int) -> tuple[str, dict | None]:
        pr = self.graphql(self.PENDING, owner=self.owner, repo=self.repo, number=int(number))["repository"]["pullRequest"]
        mine = next((r for r in pr["reviews"]["nodes"] if r["viewerDidAuthor"]), None)
        return pr["id"], mine

    def drafts(self, number: int) -> list:
        _, review = self._pending(number)
        return [{"id": c["id"], "body": c["body"], "replyTo": None, "path": c.get("path")}
                for c in (review or {}).get("comments", {}).get("nodes", [])]

    def draft(self, number: int, body: str, path=None, line=None, reply_to=None, resolve=False, side="new") -> dict:
        """Everything goes into your single pending review, which GitHub keeps unpublished. A general
        remark is appended to that review's body (GitHub has no other unpublished general comment)."""
        pr_id, review = self._pending(number)
        review_id = review["id"] if review else self.graphql(
            "mutation($pr:ID!){addPullRequestReview(input:{pullRequestId:$pr}){pullRequestReview{id}}}", pr=pr_id
        )["addPullRequestReview"]["pullRequestReview"]["id"]
        if reply_to:
            data = self.graphql("mutation($review:ID!,$thread:ID!,$body:String!){addPullRequestReviewThreadReply("
                                "input:{pullRequestReviewId:$review,pullRequestReviewThreadId:$thread,body:$body}){comment{id}}}",
                                review=review_id, thread=reply_to, body=body)
            return {"id": data["addPullRequestReviewThreadReply"]["comment"]["id"], "draft": True,
                    "note": "resolve the thread yourself after publishing" if resolve else ""}
        if path and line:
            data = self.graphql("mutation($review:ID!,$path:String!,$line:Int!,$body:String!,$side:DiffSide!){addPullRequestReviewThread("
                                "input:{pullRequestReviewId:$review,path:$path,line:$line,side:$side,body:$body}){thread{id}}}",
                                review=review_id, path=path, line=int(line), body=body, side="LEFT" if side == "old" else "RIGHT")
            return {"id": data["addPullRequestReviewThread"]["thread"]["id"], "draft": True}
        current = (review or {}).get("body") or ""
        self.graphql("mutation($review:ID!,$body:String!){updatePullRequestReview(input:{pullRequestReviewId:$review,body:$body}){clientMutationId}}",
                     review=review_id, body=(current + "\n\n" + body).strip())
        return {"id": review_id, "draft": True, "note": "added to the pending review's body"}

    def draft_delete(self, number: int, draft_id: str) -> dict:
        self.graphql("mutation($id:ID!){deletePullRequestReviewComment(input:{id:$id}){clientMutationId}}", id=draft_id)
        return {"deleted": draft_id}

    def mr_create(self, source, target, title, body, reviewers, draft, assignee_me=False) -> dict:
        args = ["gh", "pr", "create", "-R", self.project, "--head", source, "--base", target, "--title", title, "--body", body]
        args += (["--draft"] if draft else []) + [x for user in reviewers for x in ("--reviewer", user)]
        args += ["--assignee", "@me"] if assignee_me else []
        out = self.run(args, self.env, None)
        return {"created": True, "output": out.strip().splitlines()[-1] if out.strip() else ""}

    def mr_retarget(self, number: int, target: str) -> dict:
        self.run(["gh", "pr", "edit", str(number), "-R", self.project, "--base", target], self.env, None)
        return {"number": number, "target": target}


def adapter(forge: dict, run: Runner = default_runner):
    kinds = {"gitlab": GitLab, "github": GitHub}
    if forge.get("kind") not in kinds:
        raise ForgeError(f"unknown forge kind: {forge.get('kind')!r}")
    return kinds[forge["kind"]](str(forge["project"]), forge.get("host"), run)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="forge_cli.py", description=__doc__.split("\n")[0])
    parser.add_argument("--cwd", default=".")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("whoami"); sub.add_parser("protected"); sub.add_parser("repo")
    p = sub.add_parser("mrs"); p.add_argument("--mine", action="store_true"); p.add_argument("--source"); p.add_argument("--reviewer-me", action="store_true")
    p.add_argument("--state", choices=["opened", "merged"], default="opened"); p.add_argument("--limit", type=int)
    for name in ("mr", "diff", "drafts"):
        sub.add_parser(name).add_argument("number", type=int)
    p = sub.add_parser("pipeline"); g = p.add_mutually_exclusive_group(required=True); g.add_argument("--mr", type=int); g.add_argument("--branch")
    p = sub.add_parser("log"); p.add_argument("job"); p.add_argument("--tail", type=int, default=150)
    p = sub.add_parser("threads"); p.add_argument("number", type=int); p.add_argument("--unresolved", action="store_true")
    p = sub.add_parser("draft"); p.add_argument("number", type=int); p.add_argument("--body-file", required=True)
    p.add_argument("--path"); p.add_argument("--line", type=int); p.add_argument("--side", choices=["new", "old"], default="new")
    p.add_argument("--reply-to"); p.add_argument("--resolve", action="store_true")
    p = sub.add_parser("draft-delete"); p.add_argument("number", type=int); p.add_argument("draft_id")
    p = sub.add_parser("mr-create"); p.add_argument("--source", required=True); p.add_argument("--target", required=True)
    p.add_argument("--title", required=True); p.add_argument("--body-file", required=True); p.add_argument("--reviewer", action="append", default=[]); p.add_argument("--draft", action="store_true"); p.add_argument("--assignee-me", action="store_true")
    p = sub.add_parser("mr-retarget"); p.add_argument("number", type=int); p.add_argument("--target", required=True)
    args = parser.parse_args(argv)

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from quorum_config import ConfigError, load
    try:
        forge = adapter(load(Path(args.cwd)).get("forge", {}))
        c = args.command
        if c == "whoami": result = forge.whoami()
        elif c == "protected": result = forge.protected()
        elif c == "repo": result = {"path": forge.repo() if callable(forge.repo) else forge.project}
        elif c == "mrs": result = forge.mrs(args.mine, args.source, args.reviewer_me, args.state, args.limit)
        elif c == "mr": result = forge.mr(args.number)
        elif c == "diff": print(forge.diff(args.number)); return 0
        elif c == "pipeline": result = forge.pipeline(args.mr, args.branch)
        elif c == "log": print(forge.log(args.job, args.tail)); return 0
        elif c == "threads": result = forge.threads(args.number, args.unresolved)
        elif c == "drafts": result = forge.drafts(args.number)
        elif c == "draft": result = forge.draft(args.number, Path(args.body_file).read_text(), args.path, args.line, args.reply_to, args.resolve, args.side)
        elif c == "draft-delete": result = forge.draft_delete(args.number, args.draft_id)
        elif c == "mr-create": result = forge.mr_create(args.source, args.target, args.title, Path(args.body_file).read_text(), args.reviewer, args.draft, args.assignee_me)
        else: result = forge.mr_retarget(args.number, args.target)
    except (ConfigError, ForgeError) as error:
        print(json.dumps({"error": str(error)}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
