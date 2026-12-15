# Epics

Status: built 2026-12-02 (archive, command, hook, panel, doctor); two real epics run since, see *Status (2026-12-15)*.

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
  subject.json                children: [{key, order, status, dependsOn, branch, mr, session}]
  journal.jsonl               epic events: frame, refine, run (ticket started / delivered / blocked), close
  plan.md                     order, branch chain, base, scope policy (checkpoint 0)
  decisions.md                cross-ticket decisions, read by every ticket session
  steps/                      analysts' reports of the refinement
  summary.md                  the closing report
subjects/ACME-101/            kind: ticket, epic: ACME-100
  criteria.md                 its validated criteria (checkpoint 1)
  question.md                 while its session waits for an answer
  summary.md                  written at the end of ship
```

- `subject.schema.json`: `kind` (`ticket` default, `epic`), `children`; phases `run` and `close`.
- `archive.py`: `new --kind epic`, `new --epic`, `child <EPIC> <KEY> [--order --status --depends
  --branch --mr --session]`, `next <EPIC>` (the ticket in progress, else the first pending one whose
  dependencies are delivered; exit 1 with the reason), `path <KEY>`.
- The epic lead journals on the epic only: an `archive.py` call on a ticket would attach its session,
  and its panel, to that ticket.

## Tracker

- Configuration `tracker.children`: how to list an epic's tickets. Jira: a JQL template
  (default `parent = {key}`); GitHub: sub-issues. The `tracker` skill lists them.
- Dependencies come from the tracker links (`blocks`) plus what the analysts find; the order
  proposal says which is which.

## Ticket sessions

The epic lead starts each ticket as a full Claude Code session in the background:

```sh
claude --bg --name "quorum ACME-101" "/quorum:quorum ACME-101 dev --epic ACME-100"
```

- It loads the same plugins, hooks and rules: guards and journal work as in any session. It inherits
  the default permission mode, which must be the epic session's for messages to pass.
- It reads what is settled (`plan.md`, `decisions.md`, `criteria.md`) and does not ask it again.
- The epic lead follows it with `SendMessage … notify_when_idle`: told each time it stops (a question,
  delivered, blocked, exited).
- The session hook writes what a ticket session waits for (a permission, an answer) to its journal
  (`session waits: …`, once per wait): the panel shows it with `claude attach "quorum <KEY>"`.

### Talking to you

A background session has nobody to ask. Decided: relay (2026-12-02), proven by the spike below.

1. **Relay**: the ticket lead writes its question or checkpoint to the archive
   (`waiting`, with the options), prints it and ends its turn; the epic lead asks you and sends your
   answer to the ticket session by name (cross-session message). See the spike below.
2. **Attach** stays possible: `claude attach <id>` opens a ticket session to look or answer there.

## Panel

Epic view: the ordered tickets with status, branch, merge request and pipeline; the running ticket
expanded below with its phase and roles. The panel still only reads files.

## Failure and rework

- A blocked ticket does not hold the others: the epic lead proposes the next ticket that does not
  depend on it, or stops.
- Review comments on an earlier merge request of the chain: `/quorum ACME-102 rework` on your
  request, then the chain is rebased (`rebase` skill) and the running ticket is told its base moved.

## Spike (2026-12-02)

Found so far (2026-12-02):
- `claude --bg` refuses a workspace that was never trusted interactively ("Workspace not trusted"):
  the doctor must check the project is trusted.
- In auto mode, the classifier denies a session that starts another autonomous session: the epic
  lead needs an explicit permission rule (`Bash(claude --bg:*)`), documented in the README and
  checked by the doctor.

Then, with the project trusted and the rule in place:
- the background session loads the plugins (`CLAUDE_CODE_PLUGIN_DIRS`), runs the hooks and starts
  subagents, quorum roles included (`quorum:analyst` answered with its verdict line);
- a question asked with **AskUserQuestion blocks** the session ("input needed"): a message sent to it
  stays queued and does not answer it. A ticket session must never use it;
- a question **written as text at the end of a turn** leaves the session idle; a cross-session
  message from the epic lead (SendMessage to its `--name`) starts its next turn with the answer.
  The receiver sees the sender's session name: the ticket brief must say that answers come from the
  epic lead's session, and both run in the same permission mode (a session in another mode holds
  such messages for its user's approval).

So the relay is:
1. the ticket session writes `waiting` to the archive with the question and its options, prints
   `QUESTION: …` and ends its turn;
2. the epic lead, notified (`SendMessage … notify_when_idle` or a Monitor on the journal), asks you
   with AskUserQuestion in the epic session;
3. it sends your answer to the ticket session by name; the ticket session journals it (`you done`)
   and goes on.

Left to measure on the first real epic: the cost of one session per ticket.

## Findings from the first real epic (2026-12-07)

Two relay failures, both seen several times on one epic. Both addressed in 27bb5eb (2026-12-08), see
*Status* below.

1. **The idle notice misses questions.** A ticket session that writes its question and, in the
   same turn, keeps roles running in parallel never goes idle, so `notify_when_idle` never fires and
   the epic lead never relays the question. The user found it by attaching to the session.
   Fix: the epic lead watches the ticket journal for new `waiting` / `blocked` entries (a Monitor or
   a background watcher, re-armed after each hit, ended when the subject is `done`) and treats the
   idle notice as a secondary signal only. The `quorum` skill's *Follow it* step should say so.
2. **A waiting session becomes unreachable.** Once the harness marks a ticket session `blocked`
   (waiting for input or for a permission), cross-session messages to it fail with "not
   reachable", by name and by id. The only way through was `claude attach <id>` and the user pasting
   the answer, after which the session talked to the user directly (review questions, checkpoint 2,
   push go) and the epic lead lost the thread.
   Fix to choose: the ticket session must end its turn after `QUESTION:` without anything left that
   waits for input; and the epic lead needs a fallback when a send fails: stop the session and
   restart it with the answer in its prompt (`claude --bg … "/quorum:quorum <KEY> <phase> --epic
   <EPIC>"` plus the answer), journaled as such.

Also seen: a ticket session that ends its turn right after opening the merge request, before the
pipeline result, `summary.md` and `close`; the epic lead had to send it back. And repeated idle
notices for the same stop when re-subscribing to a session already idle: the lead should not
re-subscribe in a loop but watch the journal or the pipeline instead.

### Status (2026-12-15)

1. Idle notice: **fixed**. The epic lead follows each ticket with `scripts/follow.py` under a Monitor
   (`asks`, `blocked`, `waits for a permission`, `answered`, `closed`); the idle notice is only a
   second signal (`commands/quorum.md`, *Follow it*).
2. Unreachable session: **worked around**, cause still unknown. The ticket session never uses
   AskUserQuestion and ends its turn after `QUESTION:`; when a send fails, the lead writes
   `answer.md`, which the session reads at the start of every turn, and the user wakes it with
   `claude attach`. Restarting the session with the answer in its prompt was not needed.
3. Early end of turn: **fixed**, the ticket session follows the pipeline (30 minutes at most), writes
   `summary.md` and closes before ending its turn.

On the second real epic (2 tickets, 2026-12-11) no question was lost and no session was
unreachable; the only relay stop was a permission prompt in a ticket session, answered with
`claude attach`. Too small to call it settled: watch the next epic.

