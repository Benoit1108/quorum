# quorum

A team of Claude Code agents that carries a ticket from refinement to merge request — and
**accepts nothing on the word of a single agent**. Every report is a claim: the lead re-runs the
tests, the static analysis and the diff before the next step, and two human checkpoints frame the
work (the refined ticket, then the delivery).

> Status: phases 0 to 4 and 6 (epics) of the [roadmap](ROADMAP.md) are built; the team is being proven on two real
> projects before a first release.

## How it works

```
you ──▶ /quorum ACME-123 ──▶ the lead (your session)
                               │ frames: real state, frozen base, data access, scope policy
                               │ refine: analyst ──▶ checkpoint 1 (your go on the criteria)
                               │ dev:    tester (red first) ──▶ backend / frontend ──▶ ux · a11y · security
                               │ review: reviewer, two loops at most
                               │ ship:   shipper's plan ──▶ checkpoint 2 ──▶ commits, merge request, pipeline
                               │ rework: human review threads ──▶ fixups and draft answers
                               ▼
          after every role: the lead re-runs what the role claims, and records it
```

| Layer | Form | Role |
| --- | --- | --- |
| Orchestration | the `/quorum` command | phases, briefs, verification, questions, checkpoints |
| Roles | 9 subagents | `analyst`, `tester`, `backend`, `frontend`, `ux`, `a11y`, `security`, `reviewer`, `shipper` — each ends its report with a verdict line |
| Skills | 7 skills | `mr`, `chain`, `pipeline`, `rebase`, `review`, `rework`, `tracker` |
| Guards | hooks | git guard, end-of-turn checks, automatic journal of the roles, notifications, rule sync |
| Archive | local files | one directory per ticket: schema-checked state, journal, every role's report |
| Epics | the same command | the whole epic refined first, then each ticket run in its own background session; the lead relays their questions |
| Panel | a mod | reads the archive and shows phase, roles, checks and journal beside the chat — a role opens its transcript in the main view, or its brief and report; for an epic, its tickets and what each waits for; it writes nothing |
| Adapters | `scripts/forge_cli.py` | GitLab and GitHub behind one normalised interface that never publishes a review |
| Project pack | your files, outside this repository | configuration, knowledge (guides, rules, decisions), per-role and per-skill addenda |

This repository holds no host, no project key, no token and nobody's name: everything that identifies
a project lives in its pack.

## Requirements

- Claude Code with plugin support; the panel needs a version with mods (everything else works
  without it).
- Python 3.11+ with pip. quorum installs its two libraries (PyYAML, jsonschema) itself, once, at the
  first session start, in `~/.local/share/quorum/pylib`: nothing touches your system Python.
- `git`, and the CLI of your forge: `glab` for GitLab, `gh` for GitHub, authenticated.
- Optional: `notify-send` for desktop notifications; `npx` and `codium`/`code` for the guides'
  preview style.

## Install

One command, in Claude Code or a shell:

```sh
claude plugin install quorum --marketplace Benoit1108/quorum
```

It adds the marketplace, then installs the team and its panel (`quorum-panel`, a dependency). Restart
Claude Code; the first session start installs the Python libraries. While the repository is private,
this works for accounts that can read it, with git credentials set up for GitHub.

To work on quorum itself, load it from a clone instead:
`claude --plugin-dir ~/code/quorum --plugin-dir ~/code/quorum/panel`.

## Configure a project

quorum looks for the configuration of the directory you work in, first match wins:

1. the file named by `QUORUM_CONFIG`;
2. `.quorum/config.yaml` in the directory or a parent;
3. `~/.config/quorum/projects.yaml`, a map `{<directory>: <config file>}` — for a pack that must
   live outside the repository (a public repository, or one you cannot add files to).

Start from [`config.example.yaml`](config.example.yaml); the schema
[`schema/config.schema.json`](schema/config.schema.json) documents every key. Then, from the project:

```sh
python3 ~/code/quorum/scripts/doctor.py      # or /quorum-doctor in a session
```

It checks the configuration, the archive, the forge login, the commands, the knowledge folders, the
rules and the notifications, and says exactly what to fix.

A pack usually holds:

| Piece | Key | What it is |
| --- | --- | --- |
| Configuration | — | forge, tracker, commit format, checks per zone of the code, data access, models |
| Knowledge | `knowledge.guides`, `rules`, `decisions` | the project's guides; path-scoped rules are copied into the repository at each session start |
| Addenda | `addenda` | `_common.md`, `<role>.md`, `<skill>.md`: the project's own rules, read first |
| Aliases | `aliases` | an existing team's subagent types that play quorum roles while you migrate |

[`knowledge/METHOD.md`](knowledge/METHOD.md) says how to write the guides; `knowledge/templates/`
holds a module guide, a mechanism guide and a rule.

## Use

```
/quorum ACME-123            run the team on a ticket
/quorum ACME-100            run a whole epic, ticket after ticket
/quorum ACME-123 rework     handle the human review of its merge request
/quorum-panel               reopen the panel
/quorum-doctor              check the setup
```

**An epic** ([design](docs/design/epics.md)): the lead lists its tickets, you choose the order, the
whole epic is refined (checkpoint 1 per ticket), then each ticket runs to its merge request in its own
background session (`claude --bg`, named `quorum <KEY>`), the next one starting as soon as the
previous one is delivered. Every question and checkpoint 2 of a ticket comes back to you in the epic's
session; `claude agents` lists the ticket sessions and `claude attach "quorum <KEY>"` opens one. On
Linux, `python3 scripts/open_session.py --install` once makes the panel's `claude attach` lines
clickable links, and every notification about a ticket session has an *Open the session* button:
both open it in a new terminal tab (`notify.open` to choose the terminal). Two
prerequisites, checked by the doctor: the project was trusted once in an interactive session, and
`"Bash(claude --bg:*)"` is in `permissions.allow` of `~/.claude/settings.json`.

The skills also work on their own: open a merge request (`mr`), see the branch chain (`chain`),
diagnose a red pipeline (`pipeline`), rebase all your branches (`rebase`), review someone else's
merge request (`review`), handle the feedback on yours (`rework`).

## What this plugin can do on your machine

Read this before installing. A plugin runs with your permissions.

- **Hooks run on every session** of a configured project, as Python scripts:
  - before each shell command, `guard_git.py` reads the command and may **refuse** it (commit or push on
    a protected branch, force push without lease, amend during a rebase, tool attribution, a role that
    tries to commit or push); it never runs the command itself;
  - after a shell command and around each subagent, `session.py` writes the archive
    (`~/.local/share/quorum/<project>/`) and may send a desktop notification;
  - at session start, it **copies** the pack's rules into the repository (`knowledge.rulesTarget`),
    removing only the files it installed itself;
  - in a background session (`claude --bg`), `ask_guard.py` **refuses** AskUserQuestion: nobody would see the
    dialog; the session writes its question to the archive for the epic's lead to relay;
  - at the end of a turn, `end_of_turn.py` **runs the commands of your configuration** (`checks.*`) on
    the files this session wrote (Edit, Write, its roles included), and on nothing if it wrote none.
    Only commands you wrote in your own configuration are run. A failed `preflight`, a broken
    environment (container not running, variable missing) or the same failures as the last block
    only warn.
- **Epics start Claude Code sessions**: for an epic, the lead runs `claude --bg` once per ticket. Each
  is a full session with your permissions and default permission mode, running in the background
  until it delivers its ticket; the lead sends it your answers as cross-session messages.
- **Network**: the forge CLI you configured (`glab`, `gh`) for reads, and for the writes listed below;
  `ntfy` only if you configure a topic file; `pip` once, from PyPI, when PyYAML or jsonschema is
  missing at a session start. Nothing else.
- **Writes outside your machine**, always after your explicit go in the conversation: commits and
  pushes (by the lead, never by a role), merge request creation and retargeting, tracker comments and
  transitions. Reviews are only ever left as **drafts** (GitLab draft notes, GitHub pending review):
  no code path submits, approves, merges or resolves; a test fails if one appears.
- **Secrets**: no token is read by quorum; the forge CLIs use their own login. Roles are told never to
  read secret files or copy client data from remote environments.
- **The panel** only reads files; it runs no process and makes no network call. A click on a role
  switches the main view to that role's transcript, as the tasks list does.

## Develop

```sh
python3 -m unittest discover -s tests       # unit and end-to-end tests of scripts and hooks
claude plugin test panel                    # the panel's tests
python3 scripts/build-agents.py             # agents/ is built from roles/ (CI checks it)
scripts/leak-guard.sh                       # nothing from a real project may enter the repository
```

The leak guard reads its deny-list from `~/.config/quorum/denylist` (or `QUORUM_DENYLIST` in CI), never
from the repository. Enable the git hooks with `git config core.hooksPath .githooks`.

## License

MIT — see [LICENSE](LICENSE).
