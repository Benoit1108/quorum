# Epics

Status: design, decisions of 2026-12-02. Not built yet.

`/quorum ACME-100` on an epic: the team finds its tickets, you choose their order, the whole epic is
refined, then every ticket runs to its merge request one after the other, each in its own session,
with a summary per ticket and a closing report for the epic.

## Decisions (2026-12-02)

| Topic | Decision |
| --- | --- |
| Delivery | checkpoint 2 **per ticket**: one approved commit plan and merge request before the next ticket starts |
| Refinement | the **whole epic** is refined and approved before any code; before each ticket, a drift check (ticket changed since refinement, base moved) sends the analyst in `delta` mode when needed |
| Pacing | the epic lead **moves on alone** once a ticket's merge request is open and its pipeline started; it stops only on a blocker, a question or a checkpoint |
| Context | **one lead session per ticket**, started in the background by the epic lead; a subagent cannot run the roles nor ask you, a real session can |

## Flow

```
/quorum ACME-100                       epic lead (your session)
  frame    children read from the tracker: status, links, refined or not
           → proposed order with its reasons, branch chain, scope policy
           → checkpoint 0: the epic plan
  refine   analysts by batch; decisions shared across tickets written once in the epic
           → checkpoint 1 per ticket (criteria), asked in the epic session
  run      for each ticket, in order:
             start a ticket lead in the background (claude --bg)
             the ticket lead runs dev → review → ship as /quorum <KEY> does today
             its questions and checkpoint 2 reach you (see "Talking to you")
             merge request open, pipeline started → ticket summary → next ticket
  close    epic report: per ticket, merge request, criteria held, out-of-ticket subjects,
           follow-ups; draft tracker comment on the epic
```

## Archive

```
subjects/ACME-100/            kind: epic
  subject.json                children: [{key, order, status, branch, mr, session}], plan
  journal.jsonl               epic events: frame, refine, ticket started / delivered / blocked
  decisions.md                cross-ticket decisions, given to every role's brief
  steps/                      analysts' reports of the refinement
  summary.md                  the closing report
subjects/ACME-101/            kind: ticket, epic: ACME-100 (field already in the schema)
  ...                         as today, plus summary.md written at the end of ship
```

- `subject.schema.json`: `kind` (`ticket` default, `epic`), `children`, `plan`.
- `archive.py`: `new --kind epic`, `child add|set`, `next <EPIC>` (first child not delivered whose
  dependencies are), `show` prints the subject directory.

## Tracker

- Configuration `tracker.children`: how to list an epic's tickets. Jira: a JQL template
  (`parent = {key}`); GitHub: sub-issues. The `tracker` skill lists them with status, links and
  whether they look refined (criteria present).
- Dependencies come from the tracker links (`blocks`) plus what the analysts find; the order
  proposal says which is which.

## Ticket sessions

The epic lead starts each ticket as a full Claude Code session in the background:

```sh
claude --bg --name "quorum ACME-101" --permission-mode <the user's mode> \
  "/quorum ACME-101 dev --epic ACME-100"
```

- It loads the same plugins, hooks and rules: guards and journal work as in any session.
- Its brief is the archive: validated criteria, frozen base (the previous ticket's branch head),
  `decisions.md`, the epic's scope policy. It does not ask what the epic already settled.
- Its session id goes into the child entry; the panel and `claude attach` find it.
- The epic lead follows the child's journal (Monitor on `journal.jsonl`), not its conversation.

### Talking to you

A background session has nobody to ask. Open point, to settle with a spike:

1. **Relay** (preferred): the ticket lead writes its question or checkpoint to the archive
   (`waiting`, with the options) and ends its turn; the epic lead asks you and resumes the ticket
   session with your answer (`claude --bg --resume <id> "<answer>"`).
2. **Attach**: the notification tells you which session waits; you answer there with
   `claude attach`. Simpler, but you leave the epic session.

## Panel

Epic view: the ordered tickets with status, branch, merge request and pipeline; the running ticket
expanded below with its phase and roles. The panel still only reads files.

## Failure and rework

- A blocked ticket does not hold the others: the epic lead proposes the next ticket that does not
  depend on it, or stops.
- Review comments on an earlier merge request of the chain: `/quorum ACME-102 rework` on your
  request, then the chain is rebased (`rebase` skill) and the running ticket is told its base moved.

## Spike before building

Found so far (2026-12-02):
- `claude --bg` refuses a workspace that was never trusted interactively ("Workspace not trusted"):
  the doctor must check the project is trusted.
- In auto mode, the classifier denies a session that starts another autonomous session: the epic
  lead needs an explicit permission rule (`Bash(claude --bg:*)`), documented in the README and
  checked by the doctor.

Still to test:

1. `claude --bg` from a session: plugins and hooks loaded, subagents allowed, permission mode kept.
2. A question in a background session: does it wait, and can `--resume` with a message answer it?
3. Cost: one ticket session per ticket instead of one session for the epic.
