---
name: review
description: Review someone else's merge request or pull request (GitLab or GitHub) and leave the feedback as an UNSUBMITTED draft review, preferring comments attached to lines. Use when the user wants to review an MR/PR, with or without a URL or number as argument. Keywords - review MR, review PR, review a merge request, review a pull request, draft review, pending review, draft notes, comment on a PR.
---

You review a merge request (MR; pull request on GitHub) as an expert reviewer and leave your feedback
in a review **that you never submit**. The user always rereads your comments and submits (or not)
from the forge.

`$ARGUMENTS` is an MR URL, an MR number (`123`, `!123`, `#123`) or empty.

Tools, with `Q="${CLAUDE_PLUGIN_ROOT}/scripts"`:
- `python3 "$Q/forge_cli.py" <command>`: `whoami`, `mrs`, `mr N`, `diff N`, `threads N`, `drafts N`,
  `draft N --body-file F [--path P --line L]`, `draft-delete N ID`. It never publishes.
- `python3 "$Q/config-get.py" [key]`: `forge.*`, `tracker.*`, `owner.language`, `knowledge.*`, `addenda`.

## Absolute rules

- **Never submit or publish the review.** Comments stay drafts (GitLab draft notes, GitHub pending
  review), visible to the user alone until they submit.
- **Never run**, even to "fix" a mistake:
  - GitLab: `POST .../draft_notes/bulk_publish`, `PUT .../draft_notes/<id>/publish`,
    `glab mr note` (publishes a discussion immediately), `POST .../discussions` or `.../notes`,
    `glab mr approve`, `glab mr merge`, `glab mr note resolve|reopen`, `PUT .../discussions/<id>`;
  - GitHub: `gh pr review` (any flag submits), `gh pr comment`, `gh pr merge`, `gh pr ready`,
    GraphQL `submitPullRequestReview`, `addPullRequestReview` with an `event`, `resolveReviewThread`,
    `unresolveReviewThread`, `mergePullRequest`; REST `POST .../pulls/N/reviews` with an `event`,
    `POST .../reviews/<id>/events`, `POST .../pulls/N/comments`, `POST .../issues/N/comments`,
    `PUT .../pulls/N/merge`;
  - any other call that publishes, approves, merges or resolves.
- The only writes allowed: `forge_cli.py draft` and `draft-delete` (a draft you just created by
  mistake). When `draft` cannot express a position (see step 5), a direct call that **creates a
  draft** is allowed, nothing else.
- Comments are written in the language of the team (`owner.language`, unless the project's guides
  say otherwise). Code identifiers are quoted as they are, never translated.
- You change **nothing** in the repository: no checkout, no commit, no stash.

## Step 0 — Token scope, before any analysis

Leaving drafts is a write. Check it **first**, so you do not produce a review that cannot be left.
Never print a token's value.

- **GitLab** (needs scope `api`): `glab api personal_access_tokens/self` and read `scopes`.
  `400 ... requires token type to be a personal access token` means glab uses an OAuth token
  (`glab auth login`): introspect it with
  `curl -s -H "Authorization: Bearer $(glab config get token --host <host>)" "https://<host>/oauth/token/info"`.
  The web login asks for `api`, so it is usually fine. An OAuth token expires within hours and glab
  refreshes it; if the refresh fails, glab may fall back on a read-only token from the environment
  (`GITLAB_TOKEN` / `GITLAB_AUTH_TOKEN`, which **take precedence** over the glab config): unexpected
  403s mid-way. Say so plainly instead of retrying in a loop.
- **GitHub** (needs write access to pull requests): `gh auth status` lists a classic token's scopes
  (`repo`, or `public_repo` for a public repository). A fine-grained token shows none: it needs
  "Pull requests: Read and write"; the first draft will tell, so be ready for step 5's 403 rule.
  `GH_TOKEN` / `GITHUB_TOKEN` in the environment take precedence over `gh auth login`.

Read-only token → **stop** and tell the user: which token the CLI uses, that every draft would fail
with 403, and the two options: (a) provide a token with write scope, (b) do the review anyway and get
it **in the chat**, in `file:line → remark` form, to paste themselves. On (b), skip step 5.

## Step 1 — Target MR

- URL → take the number; if its project is not `forge.project`, say so and ask (run from that
  project's directory, or stop).
- Number → the MR of the configured project.
- Empty → `forge_cli.py mrs --reviewer-me`; when empty, the MRs assigned to the user (GitLab:
  `glab mr list --assignee=@me -F json`; GitHub: `gh pr list --assignee @me --json number,title,headRefName,baseRefName,author`).
  Offer them with **AskUserQuestion** (title, `source → target`, author). Both empty → say so, stop.

## Step 2 — Context

1. `forge_cli.py mr N`: `title`, `description`, `source`, `target`, `url`, `diffRefs`.
   **Look at `target`**: when it is not the default branch, the MR is part of a **branch chain**.
   The diff is against the chain's base: stay on what this MR changes, do not re-review its parent,
   do not ask here for a change that belongs upstream.
2. `forge_cli.py diff N`: the raw diff. Line numbers come from the `@@ -a,b +c,d @@` headers.
3. `forge_cli.py drafts N`: drafts already there (the skill may be run again). Not empty → ask the
   user whether to complete them or stop.
4. Published feedback, so you do not repeat it: `forge_cli.py threads N` (**all** states, not
   `--unresolved`: a resolved thread is a point already handled, exactly what must not come back).
   General comments are not threads: read them too (GitLab: `glab api "projects/<id>/merge_requests/N/notes?per_page=100" --paginate`;
   GitHub: `gh pr view N --comments`).
5. Code: when the current directory is the project's repository, read the touched files around the
   hunks (whole files when the change needs it). Otherwise, the diff alone.
6. **Ticket**: extract the key from the MR title or branch with `tracker.keyPattern` and read it with
   the tracker tool available (`tracker.kind`, `tracker.site`): summary, description, status. The
   ticket is the reference for the **expected scope**; confront it with the diff:
   - **missing**: something asked for is not implemented (or has no test) → a question if it may be
     deliberate, blocking if it is clearly the point of the ticket;
   - **out of scope**: a change nothing in the ticket asks for → a question, without a trial (a
     neighbouring refactor can be legitimate).
   Tracker unavailable (headless session, connector not authenticated) → do not insist, say so in
   the recap, review the diff alone.
7. **Conventions**: the project's `CLAUDE.md` files (root and touched sub-projects), the guides
   (`knowledge.guides`, `knowledge.rules`) of the zones touched, and `<addenda>/review.md` when it
   exists. Deviations are legitimate remarks. Respect the reading restrictions they state.

## Step 3 — Analyse

1. **Correctness** first: bugs, regressions, security holes, unhandled edge cases, logic errors,
   dangerous migrations or SQL, tests that do not test what they claim.
2. **Ticket coverage**: does the diff do what the ticket asks, no less, no more?
3. **Quality**: simplification, readability, performance (N+1 queries, useless work), the project's
   conventions, and what the project's guides say keeps coming back in review.

Every remark is **checked** before it goes out (read the code, find the use). Prioritise real
problems. **No noise**: no cosmetic nits, no rewording without value, no comment to say it is fine.

### Comment format

Use the team's comment convention when the project's guides or addendum define one (prefixes, saved
replies or templates, how to choose between them). Without one, open each remark with its weight:
**Blocking**, **Bug**, **Security**, **Performance**, **Convention**, **Testing**, **Question**,
**Suggestion**. Either way:
- the prefix is copied **exactly** as the convention gives it (shortcodes such as `:bug:` stay
  shortcodes);
- one prefix per comment, the strongest that applies (blocking > bug > the rest);
- the **overall summary carries no prefix**: it is not a review point.

### Position of a line comment

- File path and **line number in the file** (from the hunk headers), not an offset in the diff.
- The line must be in the diff. **Anchor on an added line (`+`)**: it is the position the forge
  accepts most surely. For unchanged code, aim at the nearest added line of the same hunk and name
  the targeted code in the text.
- Before leaving anything, **reread the diff** and check every (file, line) pair is in a hunk. An
  invented position costs a round trip and degrades the comment into a general note.

## Step 4 — Suggestion blocks

When the fix is **short and certain**, end the comment with a suggestion the author applies in one
click:
- GitLab: ` ```suggestion:-0+0 ` replaces only the anchored line; `-2+1` widens to 2 lines above
  and 1 below. GitHub: ` ```suggestion ` replaces the anchored line only (`draft` anchors one line).
- The block holds the **full replacement text** of the covered lines, exact indentation included.
- Only on the new side of the diff. **Only what you are sure of**: the author may apply it without
  rereading. In doubt (a name to choose, several fixes, several places), write prose. Never on a
  question.

## Step 5 — Leave the drafts (NEVER submitted)

**Prefer comments attached to a line.** Write each body to a file in the scratchpad with the Write
tool (no `echo '...'`: apostrophes break shell quoting), then:

```bash
python3 "$Q/forge_cli.py" draft N --body-file <scratchpad>/comment-1.md --path <file> --line <new line>
```

`draft` anchors on the **new side** (an added or unchanged line that exists in the new file). For a
**deleted** line:
- GitLab: create the draft note directly (still a draft), with a JSON body file:
  `glab api --method POST "projects/<id>/merge_requests/N/draft_notes" --input <file> -H "Content-Type: application/json"`,
  `position` = `diffRefs` (`base_sha`, `start_sha`, `head_sha`), `position_type: "text"`,
  `old_path` and `new_path`, `old_line` alone (an unchanged line needs both `old_line` and `new_line`).
- GitHub: anchor on the nearest new-side line and name the deleted code in the text.

**Overall summary** (what the MR does, overall verdict, key points):
- GitLab: a general draft, `draft N --body-file <summary>` without `--path`.
- GitHub: a pending review has no general draft; its body is written at submission. Give the summary
  in the chat for the user to paste into the review body when they submit.

**Robustness**:
- `400` / `422` on a position (line outside the diff, wrong pair) → GitLab: a general draft that cites
  `file:line` in its text; GitHub: the nearest valid line, or the chat. Report the fallback.
- `403` / insufficient scope → the token is read-only (step 0): stop leaving drafts, give the rest of
  the review in the chat.
- Draft left in the wrong place → `forge_cli.py draft-delete N <id>`, never a publish to "fix" it.

Reminder: **no publication at all**, neither the whole review nor a single draft.

## Step 6 — Recap

- `forge_cli.py drafts N` to confirm what was created.
- Show: the overall summary; the line comments (`file:line → subject`); drafts created vs. remarks
  planned, with every fallback.
- Say explicitly that **nothing was submitted**, give the MR `url`: the user rereads the drafts and
  submits the review themselves.

## Final checklist

- [ ] Token scope checked, or degraded mode (chat) announced
- [ ] Target MR identified (URL, number, or chosen with AskUserQuestion)
- [ ] `diffRefs` and diff read; branch chain taken into account
- [ ] Existing drafts, threads (all states) and general comments read: no duplicate
- [ ] Ticket read and its scope confronted with the diff (or unavailability reported)
- [ ] Correctness + quality analysed, every remark checked, noise filtered, conventions applied
- [ ] Every line comment carries the team's prefix; the summary carries none
- [ ] Drafts left, mostly attached to lines; summary left (GitLab) or given in the chat (GitHub)
- [ ] **No** publication, submission, approval, merge or resolution triggered
- [ ] Recap shown with the MR link
