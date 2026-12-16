# Changelog

## 1.1.0 — 2026-12-16

Ideas borrowed from other Claude Code plugins, each kept where it fits quorum's lead and checkpoints.

- **Back after a compaction**: when a session's context is compacted or resumed in the middle of a
  ticket, the lead gets its ticket back (phase, last events, failing checks) and is told to trust the
  archive over its memory, so it does not run a finished role again.
- **Path guard** (`hooks/guard_paths.py`): no role writes a check configuration or a baseline (static
  analysis, linters, formatters), and only the tester changes an existing test. Refused at the write
  instead of found in the diff; `guards.protectedPaths` and `guards.testPaths` adjust the lists.
- **Work sent back escalates**: first the same role with the findings word for word, then a fresh role
  on a stronger model with both reports, then the user; never the same retry unchanged.
- **Role prompts**: a review focus for the analyst (inputs the criteria imply but none tests); limits
  and their neighbours, every caller, load, and "no concrete case, no remark" for the reviewer;
  boundary tests for the tester; a table of reasons that are not reasons for every role.
- **`scripts/metrics.py`**: per ticket, the lead's failed checks, work sent back, review loops and the
  user's answers, to compare the team before and after a change.
- Archive: the merge request has its own field (`set --mr`); `--link` only takes `<kind>:<KEY>`.
- Doctor: a zone root that does not exist is reported instead of crashing.

## 1.0.0 — 2026-12-15

First public release. quorum has carried real tickets from refinement to merge request since late
November 2026, rework rounds and epics included.

**The team**
- `/quorum <ticket>`: a lead that frames the ticket, then runs refine, build, review and ship with
  nine roles (analyst, tester, backend, frontend, ux, a11y, security, reviewer, shipper).
- The lead re-runs what each role claims (tests, static analysis, the diff) before the next step.
- Two human checkpoints: the numbered criteria, then the delivery (commits, push, merge request).
- `/quorum rework`: human review threads on the merge request become fixups and draft answers.
- Epics: one background lead session per ticket, in order, followed from the epic's session.

**Forges and trackers**
- GitLab and GitHub through `glab` and `gh`; Jira (through the session's Atlassian connector) or
  GitHub issues as the tracker.
- The criteria comment on the ticket at checkpoint 1 or at delivery (`workflow.criteriaComment`).

**The panel** (`quorum-panel`)
- A pane beside the chat: the ticket and its phase, the roles with their verdicts, the lead's
  checks, a journal in words; for an epic, its tickets and what their sessions wait for.
- In the chat: each role in its colour with its verdict, the lead's re-runs, the checkpoints with
  what they ask you to approve, and a band above the prompt when it is your turn.
- Colours set per project (`panel.colors`), the spinner can be turned off (`panel.spinner`).

**Safety**
- Git guards: no commit or push on a protected branch, no force push without a lease, no tool
  attribution, and a role never commits, pushes or opens a merge request: the lead does, after your go.
- Tracker writes always ask first (`guards.askTools`), whatever the permission mode.
- An archive per project outside the repository: subject, journal, checks, summary.
- `scripts/tokens.py`: tokens spent on a ticket, per role, from the local transcripts.

**Projects**
- One YAML configuration per project, validated by a schema; `/quorum-doctor` says what to fix.
- A knowledge layer: guide templates, a path verifier, rules synced into the project.
