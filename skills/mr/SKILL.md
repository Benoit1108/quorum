---
name: mr
description: Open a merge request (GitLab) or pull request (GitHub) from the current branch, in the project's format - title in the commit format with the ticket key, description derived from the commits and the ticket, target = the real base of the branch chain, reviewers by area touched. Nothing is pushed or created before the user's go. Use when the user wants to create or open an MR / PR for their branch. Keywords - create MR, open merge request, new pull request, open PR, MR from my branch, mr create, pr create.
argument-hint: "[branch] [--draft]"
---

You open a merge request for the current branch, in the project's format. Creating it notifies the
reviewers: **nothing is pushed or created before the user's explicit go.**
When the caller says the go is already given (quorum's checkpoint 2 approved the push and this draft),
that is the go: do not ask again, unless what you would open differs from the approved draft.

`$ARGUMENTS` may hold a branch name (default: the current branch) and/or `--draft`.

Tools, with `Q="${CLAUDE_PLUGIN_ROOT}/scripts"`:
- `python3 "$Q/config-get.py" [key]` — the project configuration. No configuration: run
  `python3 "$Q/doctor.py"`, show its output and stop.
- `python3 "$Q/forge_cli.py" <command>` — the forge (GitLab or GitHub), normalised JSON.

Before anything, read the project's **workflow guide and CI guide** among `knowledge.guides`, and the
pack's addendum `<addenda>/mr.md` when it exists: the project's rules (title format details, labels,
whether a draft runs a pipeline, approval rules) live there and override the defaults below.
Write the title and description in `owner.language`; code identifiers stay as they are.

## Absolute rules

- **Never create the MR before showing** title, source, target, description, reviewers and draft
  flag, and getting the go.
- **Never open an MR from a protected branch.** Read the list (`forge_cli.py protected`, or
  `forge.protectedBranches` when it is a list); never assume it.
- **Never push without the go.** The push is part of what the user validates.
- No label, milestone or squash option unless the project's workflow guide asks for one.
- Never rewrite history (reword, re-author) without the user's agreement.
- No tool attribution in the title or description when `commit.forbidAttribution` is not `false`.

## Step 1 — Checks first

```bash
git branch --show-current
git status --porcelain                  # uncommitted changes will not be in the MR: say so
git fetch --prune
python3 "$Q/forge_cli.py" mrs --source <branch>   # an open MR already exists? then nothing to create
```

**Commit-format pre-flight** — a CI lint on commit subjects fails the pipeline as soon as the MR
exists. Check every subject **before** opening (`git log --format='%h %s' origin/<base>..HEAD`)
against `commit.pattern` (regex) and `commit.format`, and the project's CI guide for the allowed
lists (types, emojis, scopes, ticket prefixes). Subjects open with an action verb.

**Author e-mail pre-flight** — when `commit.authorEmailPattern` is set, every commit must match it
(an approval rule may refuse foreign authors):

```bash
git log --format='%h %ae' origin/<base>..HEAD   # each e-mail must match commit.authorEmailPattern
```

A faulty commit is fixed **before** opening, with the user's agreement (interactive rebase is not
available: `amend!`/`fixup!` commits then `GIT_SEQUENCE_EDITOR=cat git rebase -i --autosquash <base>`;
e-mail: fix `user.email`, then `git rebase --exec 'git commit --amend --no-edit --reset-author' <base>`).

## Step 2 — Find the real target

**The target is not the default branch by default**: the branch is often stacked on another feature
branch that has its own open MR.

```bash
python3 "$Q/forge_cli.py" mrs            # every open MR, all pages
```

Candidate bases = the `source` of every open MR + the integration branches named in the workflow
guide + the protected branches. Keep the one whose merge-base with the branch is the most recent:

```bash
git merge-base --is-ancestor origin/<candidate> HEAD && git rev-list --count origin/<candidate>..HEAD
```

The candidate that is an ancestor with the fewest commits ahead wins. If two remain plausible,
**ask** (AskUserQuestion): a wrong target pulls commits that are not the user's into the MR.

## Step 3 — Title

The commit format (`commit.format`), even if the forge does not lint titles. Example:
`fix ACME-123 (api) Orders • Round the order total once, after discounts`.

- **ticket key**: from the branch name or the commits, matching `tracker.keyPattern`; never guessed;
- **scope / type / module**: as `commit.format` and the CI guide define them, deduced from the
  ticket and the paths touched; when in doubt, ask.

## Step 4 — Description

Unless the repository has an MR template (`.gitlab/merge_request_templates/`,
`.github/pull_request_template.md`) or the workflow guide sets one: a factual bullet list of what
the MR does, no decorative heading, **ten lines at most** above the fold, starting with where a
reviewer should look first. Longer material (decisions, per-commit detail, criterion table when it
is long) goes into `<details><summary>…</summary>…</details>` blocks, which both forges collapse.
When quorum's shipper drafted the description, keep its shape.

- read the **ticket** in the tracker (`tracker.kind`, `tracker.site`) with the tools available, to
  frame the intent (summary, description, status);
- one bullet per significant change, naming the classes, routes, columns concerned;
- flag explicitly what needs attention: migration, API contract change (hence a paired frontend
  branch), refactor without functional change, dependency on an unmerged parent MR;
- no "Summary" section, no auto-fill from commit bodies (`--fill` gives an off-style result).

## Step 5 — Reviewers

Reviewers depend on the **area touched**, not on a fixed list. Start from `forge.reviewers` (by area),
then cross-check with recent MRs that touched the same directories (`forge_cli.py mrs`, then
`forge_cli.py mr N` for their `reviewers`). Propose the list with **AskUserQuestion** and let the
user decide. The user is the assignee.

## Step 6 — Draft or not

A ready MR opens **not draft**. On some forges or CI setups **a draft MR has no pipeline** (check the
CI guide): nothing would be verified. Open as draft only if, and say which:

- the work is incomplete and the MR shows a direction;
- it depends on an unmerged base and must not be reviewed before it.

Red local checks (every `checks` command of the zones touched, `localOnly` ones included, since the
CI does not run them) are fixed before opening, not hidden behind a draft.

## Step 7 — Create, after the go

Show the full recap (title, source, target, reviewers, assignee, draft, full description, and that
the branch will be pushed), wait for the go, then:

```bash
git push -u origin <branch>                       # part of the validated go
body=$(mktemp)                                    # outside the repository; write the description there
python3 "$Q/forge_cli.py" mr-create --source <branch> --target <base> --title "<title>" \
  --body-file "$body" --reviewer <user1> --reviewer <user2> --assignee-me [--draft]
```

`forge_cli.py mr-create` does not push; `--assignee-me` assigns the user. Any later `glab` / `gh`
command takes `-R` from `forge_cli.py repo` (its `path`), never `forge.project`: on GitLab that may be
a numeric id, which `glab -R` refuses.

## Step 8 — After creation

- give the MR URL;
- the pipeline starts (unless draft without pipeline): offer to follow it
  (`forge_cli.py pipeline --mr N`). Known permanently-red non-blocking jobs are listed in the CI guide;
- **protected target** (read, never assumed): an approval rule may stay red until someone who
  neither opened nor committed to the MR approves it. An approval may not re-run anything: re-running
  the job is done **only on the user's go**. On a chain MR (unprotected target) it usually passes;
- if the MR sits in a chain, flag the child MRs that will need retargeting once it merges — the
  `chain` skill gives the full view.

## Final checklist

- [ ] Source is not protected (list read), no MR already open for the branch
- [ ] Commit subjects match `commit.pattern` / the CI guide, author e-mails match
      `commit.authorEmailPattern`, **before** opening
- [ ] Target = real base of the chain, checked by merge-base, not the default branch by habit
- [ ] Title in `commit.format`, ticket key read, not guessed
- [ ] Not draft if ready (a draft may have no pipeline)
- [ ] Description in factual bullets, framed by the ticket, attention points flagged
- [ ] Reviewers proposed by area and validated by the user
- [ ] No label, milestone or squash unless the workflow guide says so
- [ ] Recap shown and **go obtained** before push and creation
