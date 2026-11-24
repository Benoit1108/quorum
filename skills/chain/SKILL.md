---
name: chain
description: Show and arbitrate the chain of branches and merge / pull requests in progress - who depends on whom, what is mergeable, what blocks what, what to retarget when a link merges. Read-only. Use to review the state of your MRs / PRs, decide the merge order, or understand the impact of a merge or a rebase. Keywords - branch chain, stacked branches, stacked PRs, my MRs, my PRs, MR status, merge order, what blocks, dependencies between MRs, branch overview.
argument-hint: "[branch | MR number]"
---

You rebuild the real state of the chain of branches and merge requests, and say what blocks what.
**Read-only skill**: no write, no push, no change to any MR — it can run at any time without risk.

`$ARGUMENTS`: a branch name or an MR number to show only its chain; otherwise everything.

Tools, with `Q="${CLAUDE_PLUGIN_ROOT}/scripts"`:
- `python3 "$Q/config-get.py" [key]` — the project configuration. No configuration: run
  `python3 "$Q/doctor.py"`, show its output and stop.
- `python3 "$Q/forge_cli.py" <command>` — the forge (GitLab or GitHub), normalised JSON.

Read the project's **workflow guide** among `knowledge.guides` (integration branches, promotion MRs,
approval rules) and the pack's addendum `<addenda>/chain.md` when it exists. Answer in
`owner.language`.

## Step 1 — Collect

```bash
git fetch --all --prune
python3 "$Q/forge_cli.py" whoami
python3 "$Q/forge_cli.py" mrs --mine     # your open MRs
python3 "$Q/forge_cli.py" mrs            # every open MR of the project
python3 "$Q/forge_cli.py" protected      # or forge.protectedBranches when it is a list
```

`forge_cli.py` reads every page. ⚠️ If you ever fall back to the raw forge CLI, **pagination is not
optional**: `glab mr list` silently stops at 30 results (pass `--per-page 100`, then `--page`), and
`gh pr list` too (pass `--limit`); `glab api --paginate` without `--output ndjson` concatenates one
JSON array per page (invalid JSON). Without it your oldest MRs vanish from the graph with no error.

The second list is essential: it reveals **other people's** MRs that target your branches. A branch
of yours that is the base of a colleague's MR is not rewritten without consequences for them.

## Step 2 — Build the graph

Nodes = `source` branches, edges `source → target`. A `target` that is the source of no MR is a
**root**: an integration branch, or a colleague's branch.

Two corrections, or the graph is wrong:

- **A protected branch is ALWAYS a root**, even when it is the source of an MR. A promotion MR
  between two protected branches (say `staging → production`) would otherwise make the lower one a
  link of the chain, and every MR targeting it would become a child of the promotion MR. Treat
  protected branches as stop points and show promotion MRs on a separate line, out of the graph.
- **To find who targets your branches, exclude protected branches from "my branches"** — otherwise
  every MR targeting them shows up as "depending on you". Only your feature branches count.

The topology is not deduced from the user's MRs alone: a base may have no MR of theirs (an
integration branch owned by a colleague). Treat it as a root, but read **its** MR if it has one: its
state conditions the exit of the whole chain.

## Step 3 — Qualify each MR

For each MR of the chain:

```bash
python3 "$Q/forge_cli.py" mr <N>               # pipeline.status, mergeable, conflicts, draft,
                                               # approvals {required, left, by}, reviewers
python3 "$Q/forge_cli.py" threads <N> --unresolved
```

- `mergeable` carries the real reason an MR cannot merge (GitLab `detailed_merge_status`:
  `not_approved`, `discussions_not_resolved`, `ci_still_running`, `conflict`…; GitHub
  `mergeable_state`: `blocked`, `behind`, `dirty`, `unstable`…). On GitHub `approvals.required` and
  `left` are `null`: say "unknown" or read the branch protection rules, never "0 left".
- **Whose turn a thread is depends on the role.** On an MR the user **authored**, an unresolved
  thread whose last note is not theirs is to handle (→ a rework). On an MR where they are a
  **reviewer**, it is the opposite: a thread whose last note is theirs waits for the author, and
  they have nothing to do. Never apply the author's rule to other people's MRs: it produces a to-do
  list that is not one.

Locally, for each branch:

```bash
git rev-list --count <branch>..origin/<base>    # behind its base
git rev-list --count origin/<branch>..<branch>  # local commits not on the remote
git rev-list --count <branch>..origin/<branch>  # remote commits not in the local branch
```

## Step 4 — Render the tree

A tree, one status line per node. Shape:

```
production  (protected, root)
├── feature/upload-storage ......... #214  ✅ CI  ⏳ 0/1 approval  📝 3 threads  ⬇️ 12 behind
├── fix/invoice-logo ............... #272  ✅ CI  ✅ approved       —            up to date
└── develop-reports  (root, not yours)
    └── reports-widgets-refactor ... #338  ❌ CI  ⏳ 0/1            📝 1 thread
        └── reports-flat-urls ...... #368  ✅ CI  ⏳ 0/1            —
            └── #394 (other-dev) ← targets your branch
```

Then what the tree does not show:

- **Merge order**: an MR cannot go before its base. Give the real sequence, and the first link that
  blocks everything after it.
- **What blocks each MR**, reason by reason: red pipeline, missing approval, unresolved threads,
  conflict, draft.
- **Impact of a merge**: when a link merges, the MRs that targeted it must be **retargeted** — say so,
  do not do it (write).
- **Impact of a rebase**: branches behind their base, and colleagues' MRs that would be churned if
  you rewrite one of your branches (their threads go "outdated", their pipeline restarts).
- **Orphans**: local branches with no open MR, MRs whose base was merged or deleted.

## Step 5 — Point to the action

End with the next actions, each sent to the right tool:

- branches behind their base → a rebase, in chain order, with the user's go before any force-push;
- unresolved threads where the ball is in the user's court → a rework of that MR;
- red pipelines → `forge_cli.py pipeline --mr N`, then `forge_cli.py log JOB` (and the CI guide);
- MRs to retarget after a merge → a ready-to-copy command, for the user to run:
  `python3 "$Q/forge_cli.py" mr-retarget <N> --target <new base>`.

## Final checklist

- [ ] `git fetch` done before reading any ahead/behind count
- [ ] Graph built on **all** open MRs (every page), not only the user's
- [ ] Protected roots read from the forge or the configuration, not guessed
- [ ] For each MR: pipeline, approvals, `mergeable`, unresolved threads (by role), local lag
- [ ] Merge order and first blocking link stated
- [ ] Retargets and side effects on colleagues' MRs flagged
- [ ] No write performed
