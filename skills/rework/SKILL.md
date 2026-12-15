---
name: rework
description: Handle the review feedback received on one of your own merge requests or pull requests (GitLab or GitHub) - read the unresolved threads, check each remark against the code and the ticket, fix after a validated plan, then leave the answers as UNSUBMITTED drafts and nudge the reviewers. Use when the user wants to address, answer or process review comments on their MR/PR, with or without a URL or number. Keywords - review feedback, address review comments, rework MR, rework PR, answer reviewers, fix review remarks, unresolved threads.
---

You handle the review feedback on one of the user's merge requests (MR; pull request on GitHub):
check each remark, apply the justified fixes, leave the answers as **unsubmitted drafts**. The user
always rereads and submits from the forge. Counterpart of the `review` skill.

`$ARGUMENTS` is an MR URL, an MR number (`123`, `!123`, `#123`) or empty.

Tools, with `Q="${CLAUDE_PLUGIN_ROOT}/scripts"`:
- `python3 "$Q/forge_cli.py" <command>`: `whoami`, `mrs --mine`, `mr N`, `diff N`, `threads N --unresolved`,
  `drafts N`, `draft N --body-file F [--reply-to THREAD] [--resolve]`, `draft-delete N ID`. It never publishes.
- `python3 "$Q/archive.py" show|event|check|close <KEY> …`: the quorum archive of the ticket, when it has one.
- `python3 "$Q/config-get.py" [key]`: `forge.*`, `tracker.*`, `commit.*`, `checks.*`, `guards.forbid`,
  `owner.language`, `knowledge.*`, `addenda`.

## Absolute rules

- **Never publish an answer.** Every answer is a draft (`forge_cli.py draft --reply-to`). Forbidden,
  because they publish at once or act on the MR:
  - GitLab: `POST .../discussions/<id>/notes`, `POST .../discussions`, `glab mr note`,
    `POST .../draft_notes/bulk_publish`, `PUT .../draft_notes/<id>/publish`, `glab mr approve`,
    `glab mr merge`;
  - GitHub: `gh pr comment`, `gh pr review` (any flag submits), `gh pr merge`,
    GraphQL `submitPullRequestReview`, `addPullRequestReview` with an `event`, `mergePullRequest`;
    REST `POST .../pulls/N/comments`, `POST .../pulls/N/comments/<id>/replies`,
    `POST .../issues/N/comments`, `POST .../pulls/N/reviews` with an `event`, `POST .../reviews/<id>/events`.
- **Never resolve a thread directly**: no `PUT .../discussions/<id>`, no `glab mr note resolve`, no
  GraphQL `resolveReviewThread` / `unresolveReviewThread`. On GitLab, resolution rides on the draft
  (`--resolve`) and applies only when the user submits. On GitHub a draft cannot resolve: list the
  threads to resolve in the recap, the user resolves them after submitting.
- **Never push without the user's explicit go.** Never commit on the default or a protected branch
  (`forge_cli.py protected`). Respect `guards.forbid` (for example no `git stash -u`).
- **A formal re-request of review is immediate and visible** (it notifies the reviewer and resets
  their state): never without an explicit go, never before the user has submitted the answers.
- **Never resolve a git conflict without showing it** to the user first.
- No tool attribution in commits (`commit.forbidAttribution`): no `Co-Authored-By` trailer.
- **Never apply a fix without checking the remark in the code.** A review received is not an
  authority: it is a hypothesis to confront with the code and the ticket.
- Answers and commit messages in the team's language (`owner.language`, unless the guides say
  otherwise); code identifiers quoted as they are.

## Step 0 — Prerequisites

1. **Token**: leaving drafts is a write. Same check as the `review` skill, step 0 (GitLab: scope `api`,
   `glab api personal_access_tokens/self`, OAuth introspection on `400`; GitHub: `gh auth status`,
   pull requests writable; environment tokens take precedence). Read-only → **stop**: the fixes
   would be made without any way to answer. Offer the answers in the chat as the degraded mode.
2. **Repository state**, before touching history:
   ```bash
   git status --porcelain          # must be empty
   git rev-parse --abbrev-ref HEAD # must be the MR's source branch
   git fetch origin && git status -sb
   ```
   Dirty tree, wrong branch, or branch behind `origin` → **stop and ask**. Never mix work in progress
   with review fixes, never build a fixup on stale history.

## Step 1 — Target MR

- URL or number → use it (a URL from another project than `forge.project`: say so and ask).
- Empty → `forge_cli.py mrs --mine`, offered with **AskUserQuestion** (title, `source → target`,
  unresolved threads count when known).

### The ticket's archive

When the MR's ticket key (branch name or title) has a subject in the archive
(`archive.py show <KEY>` succeeds), the rework is part of that ticket, wherever it is run from: a
plain session, `/quorum <KEY> rework`, an epic's ticket session. Journal it so the panel and the
epic show it:
- now: `archive.py event <KEY> rework lead start "<N> threads from <reviewers>"`; on a delivered
  ticket it reopens the subject and counts a rework round (its epic line goes back to running);
- after the checks of step 7: `archive.py check <KEY> "<check>" "<result>" --ok|--ko`;
- after step 8: `archive.py check <KEY> "review round <n>" "<k> remarks: <f> fixed, <d> declined, <w> waiting" --ok`;
- at the end: `archive.py event <KEY> rework lead waiting "Left: <what the user must do>"`, then,
  once pushed with nothing left on your side, `archive.py close <KEY>`.

No subject: skip this, the skill works the same without quorum's archive.

## Step 2 — Threads to handle

`forge_cli.py whoami` (who spoke last), then `forge_cli.py threads N --unresolved`. Keep the threads
whose **last note is not the user's**: that is the real work left. A thread where the user answered
last waits for the reviewer: list it apart in the recap, no action. General comments are not threads:
read them too (GitLab: `glab api "projects/<id>/merge_requests/N/notes?per_page=100" --paginate`,
non-system notes; GitHub: `gh pr view N --comments`, plus the bodies of submitted reviews).

For each thread kept: its `id`, `path` and `line`, the first note in full, and the replies (they
often hold a decision already made).

## Step 3 — Context

1. **Ticket**, the arbiter of scope: key from the MR title or branch (`tracker.keyPattern`), read with
   the tracker tool available. It lets you decline a remark with a solid argument ("the ticket asks
   explicitly for X"). Unavailable → say so and go on without it.
2. **Conventions**: the project's `CLAUDE.md` files, the touched zones' guides (`knowledge.guides`,
   `knowledge.rules`), `<addenda>/rework.md` if present. Respect their reading restrictions.
3. **Branch history**, the map for deciding where to squash: `git log --oneline <target>..HEAD`.
4. **The real code** around each position (Read/Grep), not only the diff.

## Step 4 — Check each remark

Three verdicts, settled **before** any change:
- **founded** → fix;
- **already handled** → a commit after the comment covered it: no fix, the answer cites the SHA;
- **unfounded** → the code or the ticket contradicts it: no fix, a factual counter-argument.

Reviews (human or automated) may be rerun without memory of the previous round: wrong remarks, or
remarks handled last round, come back mechanically. Never fix "to please": a complaisant fix degrades
the code and the point returns next round anyway.

## Step 5 — Triage by the remark's weight

When the team prefixes its remarks (the project's guides or addendum give the list and how each one
is handled), the prefix gives the default action; the step 4 verdict may contradict it. Default:

| Weight | Default action |
|---|---|
| blocking | fix, first — it blocks the merge |
| bug, security | fix |
| performance, optimisation | fix if the gain is real and measurable in context |
| convention, testing, documentation | fix, backed by the project's guides |
| question | answer, no code — unless the answer reveals a real fault |
| suggestion | the user decides: give your opinion, do not settle alone |
| praise | nothing |

A thread without a prefix is handled on its content.

## Step 6 — Plan submitted for validation

**No change, no commit, no draft before the user's go.** Show a table, one thread per row:

| Thread | Remark (summary) | Verdict | Action | Target commit | Answer | Resolve |
|---|---|---|---|---|---|---|
| `src/Repo.php:66` | bug: missing filter | founded | add the filter | fixup `12d3546` | `Fixed in <sha>.` | yes |
| `src/Auth.php:20` | question: admin check | unfounded | none | — | argument | no |

Point out: the remarks you decline (with the argument), those needing **their** decision, the
threads waiting for the reviewer.

## Step 7 — Apply the fixes

1. Code fixes, one theme at a time.
2. Checks on the touched scope, from `checks.<zone>` (`format`, `lint`, `types`, `test`, and
   `integration` / every `localOnly` check the CI skips). A failure is reported as is, with its
   output: never announce "fixed" on a red test.
3. **Commits** — the branch is not protected, so its history can be reworked:
   - **by default, squash into the most relevant existing commit** (from step 3's log):
     `git commit --fixup=<sha>`, then `GIT_SEQUENCE_EDITOR=true git rebase -i --autosquash <target>`;
   - a **new commit** only when the fix has its own value in the history (new behaviour, a fix worth
     isolating), in the project's format (`commit.format`, `commit.pattern`); a minor fix goes in a fixup;
   - **conflict during the rebase → show it and stop.**
4. **Imposed order**: the rebase rewrites SHAs, so **validate and push before leaving the answers**,
   or they cite SHAs the forge does not know. The push is `git push --force-with-lease`: ask for the
   explicit go, and warn that existing threads may show as "outdated" (answers stay attached to their
   thread, nothing is lost).

## Step 8 — Answers as drafts

One draft per thread, never published. Write the body to a scratchpad file with the Write tool (no
`echo '...'`: apostrophes break shell quoting), then:

```bash
python3 "$Q/forge_cli.py" draft N --body-file <scratchpad>/reply-1.md --reply-to <thread id> [--resolve]
```

The body is a SHA, an argument or an answer. Never empty politeness ("thanks, good catch"):

| Case | Draft | `--resolve` |
|---|---|---|
| Fix applied | `Fixed in <sha>.` + one sentence if the fix differs from the request | yes |
| Remark already handled | the SHA of the commit that covered it | yes |
| Question with a factual answer (ticket, code) | the answer | yes |
| Remark declined, counter-argument | the argument, backed by the code or the ticket | no — the reviewer decides |
| Suggestion to settle, open debate | the opinion, worded as a proposal | no |
| Praise, or a point the user must decide | **no draft** | — listed in the recap |

- **No review prefix in answers**: prefixes are the reviewers' convention, not the author's.
- Short and factual, like the user's own earlier answers on the MR.
- If you had to interpret the request, say so in one sentence rather than pretend to a literal fix.

Robustness: `403` → stop leaving drafts, give the answers in the chat. Draft left by mistake →
`forge_cli.py draft-delete N <id>`, never a publish to "fix" it.

## Step 9 — Nudge the reviewers

The nudge **travels with the answers**: published alone while they are still drafts, it announces
work the reviewer cannot see.

1. **Recipients**: `reviewers` from `forge_cli.py mr N`; when empty, the authors of the threads handled.
   Mention only reviewers whose threads were handled — no broadcasting.
2. **The nudge is the last draft**, created after every answer. GitLab: a general draft
   (`draft N --body-file F`, no `--path`, no `--reply-to`). GitHub: a pending review has no general
   draft; give the text in the chat for the user to paste into the review body when they submit.
   Content: `@reviewer` mention, what was **fixed** (with the SHAs), what was **declined** with the
   reason in one line, what still **waits for the reviewer** (the threads set aside in step 2: this is
   the place to chase them), the state of the checks, and whether the branch was rewritten and
   force-pushed. Factual: no thanks, no "let me know".
   If no answer was left, the nudge is the only draft: valid, but tell the user what they will submit.
3. **Formal re-request of review — optional, on an explicit go, after submission** (it resets the
   reviewer's state and notifies them at once). By default **do not run it**: tell the user the
   forge's "Re-request review" button does exactly this, best clicked after submitting. Only if asked:
   - GitLab: `glab api graphql -f query='mutation { mergeRequestReviewerRereview(input: { projectPath: "<project>", iid: "N", userId: "gid://gitlab/User/<id>" }) { errors } }'`;
   - GitHub: `gh pr edit N --add-reviewer <login>`.

## Step 10 — Recap

- Threads handled: `file:line → verdict → action → resolve`;
- threads **without a draft** and why (the user's decision needed);
- threads **waiting for the reviewer**, also chased in the nudge;
- GitHub: the threads the user must resolve by hand after submitting;
- the checks' state, without embellishment;
- explicitly: **nothing was submitted**, plus the MR `url`: the user rereads and submits;
- **state for the next round**: a markdown block listing what is settled and what was declined, with
  the argument. Given to the next review as input, it keeps the same points from coming back.

## Final checklist

- [ ] Token scope checked; clean tree, right branch, up to date with `origin`
- [ ] Threads collected: unresolved, last note not the user's; general comments read
- [ ] Ticket read (or unavailability reported); every remark checked in the code before any fix
- [ ] Plan validated by the user **before** any change
- [ ] Checks run and reported faithfully, local-only ones included
- [ ] Commits: fixup by default, new commit only with its own value, project format, no attribution
- [ ] Push (`--force-with-lease`) **explicitly validated** and done **before** the answers
- [ ] Answers left as **drafts** replying to their thread, resolve per the table
- [ ] Nudge left **last** (GitLab) or given in the chat (GitHub)
- [ ] **No** publication, direct resolution, approval, merge or re-request triggered
- [ ] Recap shown, with the state block for the next round
- [ ] Ticket with a quorum subject: rework journaled (start, checks, review round, close)
