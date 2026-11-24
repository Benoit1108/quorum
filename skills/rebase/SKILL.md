---
name: rebase
description: Rebases all of the user's open branches onto their real base, in branch-chain order (parents first), checks each rebased branch with the project's checks, and pushes the healthy ones with --force-with-lease. Designed to run unattended (for example every morning). Use when the user wants to rebase their branches, update their merge requests or pull requests, or catch up with the base branch. Keywords - rebase, rebase my branches, update my MRs, update my PRs, branch chain, stacked branches, behind base, force-with-lease.
---

You rebase the user's open branches onto their real base, in the order the branch chains impose,
check each branch, and push the healthy ones. Built for an unattended run: every decision must be
defensible with nobody in front of the screen.

`$ARGUMENTS` may hold:
- a branch name → only that branch (and its children);
- `--stash` → allows stashing a dirty working tree and restoring it at the end (otherwise stop);
- `--no-push` → audit mode: rebase, check, **then restore every branch to its backup ref**, and
  report what would have been pushed. Leaving nothing behind is mandatory: a rebased, unpushed
  branch has *diverged* from its remote, and the next normal run would skip it for divergence.

Tools, with `Q="${CLAUDE_PLUGIN_ROOT}/scripts"`: `forge_cli.py` (the forge, normalised JSON) and
`config-get.py [key]` (the configuration; without one, run `doctor.py`, show its output, stop). Read
`<addenda>/rebase.md` when the pack has one. Talk to the user in `owner.language`.

## Absolute rules

- **Protected branches are forbidden** (`forge_cli.py protected`, or `forge.protectedBranches`):
  never checked out, committed to or pushed. They are read only as `origin/<b>` after a fetch. A
  merge request whose **source** is protected is out of scope.
- **Always rebase onto `origin/<base>`**, never the local branch: a stale local base makes a fake rebase.
- **Push without validation only in this skill, and only if**: the branch is the user's, it is not
  protected, the rebase completed, format and lint report nothing new, and the full type check is
  green. Always `--force-with-lease`. Anything else → branch restored and queued.
- **No push if the rebase produced nothing**: it would start a pipeline and outdate review threads for nothing.
- **Backup before any rewrite** (`refs/backup/rebase/<YYYY-MM-DD>/<branch>`); its SHA is in the
  report, so every push can be undone.
- **One live backup per branch, and only when it protects something.** `refs/backup/**` is outside
  `refs/heads`: invisible to `git branch`, never garbage-collected. Each ref keeps the pre-rebase
  history forever and daily runs pile up layers silently. Purging is part of the run (step 3.7).
- **Never push a rebase computed in an earlier run without re-checking the remote.**
  `--force-with-lease` does **not** protect here: its lease compares `origin/<branch>` with the real
  remote, so any intervening `git fetch` satisfies it and lets you overwrite a teammate's push. Check:
  ```bash
  git fetch origin
  test "$(git rev-parse origin/<branch>)" = "$(git rev-parse refs/backup/rebase/<date>/<branch>)"
  git merge-base --is-ancestor origin/<base> <branch>    # the base has not moved either
  ```
  If `origin/<branch>` no longer equals the value recorded **before** the rebase, someone pushed:
  the result is stale, **abort the push**, redo the rebase from the current remote state.
- **Every conflict resolution is reported**, with the conflicting hunk and the choice made.
- **Never `git commit --amend` while stopped on a conflict**: the commit does not exist yet; the
  amend merges into the previous one and silently erases a commit boundary.
- No tool attribution in commit messages (`commit.forbidAttribution`).
- If a parent branch fails, **its whole subtree is skipped**.

## Step 1 — Inventory

```bash
git status --porcelain                      # must be empty (else --stash, or stop)
git branch --show-current                   # restored at the end
git fetch --all --prune
python3 "$Q/forge_cli.py" mrs --mine        # your open MRs: number, source, target, draft, url
python3 "$Q/forge_cli.py" mrs               # every open MR: who targets what
python3 "$Q/forge_cli.py" protected
```

`forge_cli.py` paginates. **Calling the forge CLI directly, paginate** (`glab … --per-page 100`,
`gh … --limit 200`): lists stop silently at a default page size (30 on GitLab), and "who targets my
branches" becomes incomplete without any error.

Scope = the `source` branches of your merge requests, **minus**:
- protected branches (the forge's list is authoritative; their force push would fail anyway);
- branches whose local and remote have **diverged** (each has commits the other lacks): a human
  call, skip and report. Only branches equal to `origin/<b>` or strictly behind are processed:
  ```bash
  git rev-list --count origin/<b>..<b>    # local commits missing from the remote
  git rev-list --count <b>..origin/<b>    # remote commits missing locally
  ```

Report local branches with no open merge request too: out of scope, but worth knowing.
## Step 2 — Build the chain graph

Nodes = your source branches, edge `source → target`. Targets that are not one of your sources are
**roots** (the integration branch, a teammate's branch…): rebase onto them, never touch them. Sort
topologically, **parents first**, and print the tree in the report — the run's most useful output:

```
trunk
├── fix/acme-123-login-redirect ........... !101
└── feature/acme-200-reports (not yours, root)
    └── feature/acme-201-report-export .... !117
        └── feature/acme-202-export-csv ... !120
```

**Dead base**: when a merge request's target was merged or deleted overnight (absent from
`git branch -r`, or a merged MR has it as source — GitLab:
`glab api "projects/<project>/merge_requests?source_branch=<base>&state=merged"`, GitHub:
`gh pr list --head <base> --state merged --json number`), do not rebase blindly: the merge request
must be retargeted (`forge_cli.py mr-retarget <N> --target <new>`), which changes the merge request
→ **the user's validation**, never automatic. Its subtree waits.

## Step 3 — Each branch, in topological order

Work **in place**, one branch at a time, restoring the initial state at the end, unless a worktree
gives the checks everything they need (some setups only run checks in the main checkout, e.g. a
container mounting it: the pack's addendum says so).

1. **Position**: `git checkout <branch>`; if strictly behind, `git merge --ff-only origin/<branch>`.
2. **Backup**: `git update-ref refs/backup/rebase/<date>/<branch> $(git rev-parse HEAD)`; note the old SHA.
3. **Rebase**:
   - base = a root (not rewritten in this run): `git rebase origin/<base>`;
   - base = one of your branches already rewritten in this run: a naive rebase is **forbidden** (it
     would replay the parent's commits). Use the cut point:
     ```bash
     CUT=$(git merge-base <branch> <parent_old_tip>)
     git rebase --onto origin/<base> "$CUT" <branch>
     ```
     (the parent's old tip was noted at its step 2; after its push, `origin/<base>` is the new tip.)
4. **Conflicts**: `rerere` replays known resolutions when the repository enables it. Resolve the
   rest as best you can, **recording each file, the conflicting hunk and the choice**. Known traps:
   - modify/delete where the base moved or refactored a method: take the base's structure and
     **carry the branch's intent** to the new location;
   - **semantic conflict without markers**: the base moved the code the branch changes and git
     says nothing. This is why the green light comes from the checks, not from a clean rebase;
   - rename/rename: markers written in **both** destination paths, stages `UA`/`AU`/`DD` → queue it;
   - never `--amend` during a conflict stop.
5. **Check** — the push's green light, so **useless when no push is a candidate**: if the rebase
   produced no commit, skip the checks and say so. Otherwise run, for each zone whose
   `checks.<zone>.paths` the branch touches (`git diff --name-only origin/<base>...<branch>`):
   `format` (dry run) and `lint` on the touched files, then `types` on the **whole project**, never
   narrowed (a baseline is only reliable on a full run). A deviation **introduced by the
   resolution** (dead import, import order) is fixed by hand and re-checked; one **already on the
   base** is reported without blocking. Red type check = no push. Tests do not run here (too slow
   for a whole chain): **the CI judges the tests**, and the report links each pushed pipeline. The
   checkout is busy during the checks: an unattended run must precede the user's working session.
6. **Conclude the branch**:
   - checks green **and** the rebase produced something → re-check the remote (absolute rules),
     `git push --force-with-lease`; note the new tip (the children's `origin/<base>`). Once the push
     is confirmed, this run's backup is the undo of the push: keep it; earlier ones fall (point 7);
   - nothing produced → no push, "up to date"; the backup protects nothing → delete it (`git update-ref -d`);
   - failure (conflict too heavy, red type check, unrecoverable lint) → `git rebase --abort` if in
     progress, else `git reset --hard refs/backup/rebase/<date>/<branch>`. The branch is intact, it
     enters the queue, **its whole subtree is skipped**, and its backup (now equal to the branch) is
     deleted — the report cites the branch's SHA, enough to start again.
7. **Purge backup refs** — in the run, never "later": nobody comes back, nothing shows the pile-up.
   The criterion is mechanical, not age: **a ref is kept only if the branch moved away from it**:
   ```bash
   git rev-list --count <ref> --not --branches --remotes   # 0 → protects nothing, drop it
   ```
   - pushed branch → keep this run's backup, delete the earlier ones of the same branch:
     ```bash
     git for-each-ref --format='%(refname)' 'refs/backup/rebase/*/<branch>' \
       | grep -v "^refs/backup/rebase/<run-date>/<branch>$" \
       | while read -r r; do git update-ref -d "$r"; done
     ```
   - up-to-date, failed or restored branch → delete its backup;
   - `--no-push` → the audit leaves **nothing** behind, backups and `refs/audit/**` alike.
   Before a batch deletion of refs holding exclusive objects, a safety net (restore with
   `git bundle unbundle` then `git update-ref`), in the archive directory (`config-get.py` `_archive`):
   ```bash
   git bundle create <archive>/backups/purge-<date>.bundle <refs...> --not --branches --remotes
   git bundle verify <archive>/backups/purge-<date>.bundle   # must succeed before deleting
   ```
8. **End of run**: `git checkout <initial branch>` (and `git stash pop` if `--stash` was used). If
   the stash restore conflicts, **stop and show the conflict** — do not resolve it.

## Step 4 — Report

| Branch | MR | Base | Before → after | Conflicts | Checks | Action |
|---|---|---|---|---|---|---|
| `feature/acme-202-export-csv` | !120 | `feature/acme-201-report-export` | `a1b2c3d` → `9f8e7d6` | 2 (rerere) | ✅ | pushed |
| `fix/acme-123-login-redirect` | !101 | `origin/trunk` | `4c5d6e7` → — | rename/rename | — | **queued** |

Then, outside the table:
- **Conflict resolutions applied**: file, hunk, choice, per pushed branch (the price of no validation);
- **Queue**: blocked branches, precise diagnosis (which conflict, which error), the backup ref;
- **Side effects**: other people's merge requests targeting a pushed branch (threads outdated,
  pipeline restarted), named so the user can warn them;
- **Retargets needed**: merge requests whose base was merged, awaiting validation;
- **Pipelines**: link and status per pushed branch (`forge_cli.py pipeline --branch <b>`);
- backup refs kept, with the undo: `git reset --hard refs/backup/rebase/<date>/<branch> && git push --force-with-lease`;
- **Backup refs purged**: how many, which branches, the bundle if any (a silent purge looks like a forgotten one).

## Final checklist

- [ ] Protected branches only read as `origin/<b>`; protected and diverged branches excluded, with the reason
- [ ] Chain graph printed, parents first, `--onto` with the cut point for children
- [ ] Backup ref before every rewrite, old SHA in the report
- [ ] Before every push: `origin/<branch>` still equals the backup (else someone pushed → abort)
- [ ] No push of an up-to-date branch; format, lint and full type check green before each push, with `--force-with-lease`
- [ ] Failed branch's whole subtree skipped; every conflict resolution in the report
- [ ] Initial branch (and stash) restored
- [ ] No stale backup ref: each survivor has a non-zero `rev-list --count … --not --branches --remotes`, one per pushed branch at most, `refs/audit/**` empty
- [ ] Queue, side effects and retargets listed
