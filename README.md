<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img alt="quorum: frame, refine, your go, build, review, your go, ship" src="docs/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-57ab5a?style=flat-square"></a>
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-b083f0?style=flat-square">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-539bf5?style=flat-square">
  <img alt="GitLab and GitHub" src="https://img.shields.io/badge/forge-GitLab%20%C2%B7%20GitHub-e275ad?style=flat-square">
  <img alt="Status: pre-release" src="https://img.shields.io/badge/status-pre--release-daaa3f?style=flat-square">
</p>

<p align="center">
  <b>Nothing is accepted on the word of a single agent.</b><br>
  quorum carries a ticket from refinement to a merge request with a team of Claude Code agents.<br>
  Every report is a claim: the lead re-runs it before the next step, and you give your go twice.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#the-team">The team</a> ·
  <a href="#epics">Epics</a> ·
  <a href="#what-this-plugin-can-do-on-your-machine">Safety</a> ·
  <a href="ROADMAP.md">Roadmap</a>
</p>

<p align="center">
  <img alt="A simulated quorum session: the analyst refines, you approve the criteria, tester, backend and frontend build, the lead re-runs every check, the reviewer sends one remark back, you approve the delivery, the merge request opens" src="docs/assets/demo.gif" width="100%">
  <br><sub>A simulated session, 25 seconds: the chat on the left, the panel on the right.</sub>
</p>

## Why quorum

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🔁 Every claim re-run</h3>
      A role says the tests pass? The lead runs them. Static analysis clean? Run again. The diff does
      what the criteria say? Read again. Nothing moves to the next phase on a report alone, and each
      check lands in the journal.
    </td>
    <td width="50%" valign="top">
      <h3>✋ You decide twice</h3>
      Checkpoint 1: the refined ticket and its numbered criteria. Checkpoint 2: the commits, the
      merge request and what was left out. Anything that leaves your machine (push, merge request,
      tracker comment) waits for your go.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🗂️ Everything on record</h3>
      One folder per ticket: a schema-checked state, an append-only journal, every role's brief and
      report. Stop, come back tomorrow, resume where it was. A panel beside the chat shows it live.
    </td>
    <td width="50%" valign="top">
      <h3>🛡️ Guards, not promises</h3>
      Hooks refuse a commit on a protected branch, a push without lease, a role that tries to commit,
      a question nobody can see. Tracker writes always ask. Reviews are only ever left as drafts.
    </td>
  </tr>
</table>

## Quick start

```sh
# 1. install the team and its panel
claude plugin install quorum --marketplace Benoit1108/quorum

# 2. describe your project once: forge, tracker, checks per zone of the code
#    (start from config.example.yaml in this repository)
$EDITOR <your project>/.quorum/config.yaml
```

```text
# 3. in Claude Code, from your project: check the setup, then run a ticket
/quorum-doctor
/quorum ACME-123
```

The first session start installs quorum's two Python libraries in its own folder; nothing touches
your system Python. See [Requirements](#requirements) and [Configure a project](#configure-a-project).

## How it works

```mermaid
flowchart LR
    ticket([ticket]):::edge --> frame
    frame[frame<br/><sub>real state · frozen base</sub>]:::lead --> refine
    refine[refine<br/><sub>analyst</sub>]:::role --> go1{{✋ your go<br/><sub>criteria</sub>}}:::you
    go1 --> build[build<br/><sub>tester, red first<br/>backend · frontend<br/>ux · a11y · security</sub>]:::role
    build --> review[review<br/><sub>reviewer, 2 loops max</sub>]:::role
    review --> go2{{✋ your go<br/><sub>delivery</sub>}}:::you
    go2 --> ship[ship<br/><sub>commits · MR · pipeline</sub>]:::lead
    ship --> mr([merge request]):::done
    mr -. human review .-> rework[rework<br/><sub>fixups · draft answers</sub>]:::role
    rework -.-> mr

    classDef edge fill:#768390,stroke:#768390,color:#fff
    classDef lead fill:#539bf5,stroke:#539bf5,color:#fff
    classDef role fill:#b083f0,stroke:#b083f0,color:#fff
    classDef you fill:#daaa3f,stroke:#daaa3f,color:#1f2328
    classDef done fill:#57ab5a,stroke:#57ab5a,color:#fff
```

**After every role, the lead re-runs what the role claims and records it.** A role that reports
green tests with red ones, edits files outside its brief or leaves its role is sent back, and the
journal says so.

| Layer | Form | What it does |
| --- | --- | --- |
| Orchestration | the `/quorum` command | phases, briefs, verification, questions, checkpoints |
| Roles | 9 subagents | each ends its report with a verdict line ([the team](#the-team)) |
| Skills | 7 skills | `mr`, `chain`, `pipeline`, `rebase`, `review`, `rework`, `tracker`, also usable alone |
| Guards | hooks | git guard, tracker-write prompt, end-of-turn checks, journal of the roles, notifications, rule sync |
| Archive | local files | one folder per ticket: state, journal, every role's report |
| Panel | a mod | phase, roles, checks and journal beside the chat; it only reads files |
| Adapters | `scripts/forge_cli.py` | GitLab and GitHub behind one interface that never publishes a review |
| Project pack | your files, outside this repository | configuration, guides, rules, decisions, per-role addenda |

This repository holds no host, no project key, no token and nobody's name: everything that identifies
a project lives in its pack.

## The team

| | Role | Model | Job |
| --- | --- | --- | --- |
| 🔎 | `analyst` | Opus | reads the ticket, its history, the code and your guides; prepares the refinement, then checks the refined ticket has nothing left open |
| 🧪 | `tester` | Opus | writes the tests from the criteria **before** the code (red first), runs the suites the CI skips, drives a browser for visual criteria |
| ⚙️ | `backend` | Opus | implements until the tests pass, existing pattern first, static analysis clean |
| 🎨 | `frontend` | Opus | builds the screen once the API contract is frozen, regenerates the types |
| 🧭 | `ux` | Sonnet | states, wording and journeys against the design system |
| ♿ | `a11y` | Sonnet | keyboard, focus, names, contrast, announcements |
| 🔐 | `security` | Opus | tenant isolation, symmetric permissions, uploads, secrets, each point proven in the code |
| 👀 | `reviewer` | Opus | reviews the diff without the developer's context, against your rules and the remarks that keep coming back in human review |
| 📦 | `shipper` | Sonnet | final checks, a plan of atomic commits, the merge request draft |

The lead is your own session, on the strongest model available: it checks the others' work. Models
are set per role in the project's configuration.

## Epics

```text
/quorum ACME-100
```

The lead lists the epic's tickets and you choose the order. The whole epic is refined first, with
checkpoint 1 for each ticket. Then each ticket runs to its merge request in its own background
session (`claude --bg`, named `quorum <KEY>`), and the next one starts as soon as the previous one is
delivered. Every question and every checkpoint 2 comes back to you in the epic's session: the lead
relays your answers. Design and findings: [docs/design/epics.md](docs/design/epics.md).

<details>
<summary><b>More on epics</b>: attaching to a ticket session, notifications, prerequisites</summary>
<br>

`claude agents` lists the ticket sessions and `claude attach "quorum <KEY>"` opens one. On Linux,
run `python3 scripts/open_session.py --install` once: the panel's `claude attach` lines become
clickable links, and every notification about a ticket session has an *Open the session* button.
Both open it in a new terminal tab (`notify.open` chooses the terminal). Two prerequisites, checked
by the doctor: the project was trusted once in an interactive session, and `"Bash(claude --bg:*)"`
is in `permissions.allow` of `~/.claude/settings.json`.

</details>

## Use

```text
/quorum ACME-123            run the team on a ticket
/quorum ACME-100            run a whole epic, ticket after ticket
/quorum ACME-123 rework     handle the human review of its merge request
/quorum-panel               reopen the panel
/quorum-doctor              check the setup
```

The skills also work on their own: open a merge request (`mr`), see the branch chain (`chain`),
diagnose a red pipeline (`pipeline`), rebase all your branches (`rebase`), review someone else's
merge request (`review`), handle the feedback on yours (`rework`). On a ticket quorum knows, `rework`
journals itself in the ticket's archive, wherever it is run from.

```sh
python3 scripts/tokens.py ACME-123   # tokens spent on a ticket, per role, from the local transcripts
```

## Requirements

- Claude Code with plugin support; the panel needs a version with mods (everything else works
  without it).
- Python 3.11+ with pip. quorum installs its two libraries (PyYAML, jsonschema) itself, once, at the
  first session start, in `~/.local/share/quorum/pylib`.
- `git`, and the CLI of your forge, authenticated: `glab` for GitLab, `gh` for GitHub.
- Optional: `notify-send` for desktop notifications; `npx` and `codium`/`code` for the guides'
  preview style; `npx` for browser checks (Playwright).

## Configure a project

<details>
<summary>Where quorum looks for a configuration, and what a project pack holds</summary>
<br>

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

</details>

## What this plugin can do on your machine

Read this before installing. A plugin runs with your permissions.

<details>
<summary><b>Hooks, sessions, network, writes and secrets</b>, in full</summary>
<br>

- **Hooks run on every session** of a configured project, as Python scripts:
  - before each shell command, `guard_git.py` reads the command and may **refuse** it (commit or push on
    a protected branch, force push without lease, amend during a rebase, tool attribution, a role that
    tries to commit or push); it never runs the command itself;
  - before each MCP tool call, `send_guard.py` makes any **tracker write ask you** (comment,
    transition, new or edited ticket on Jira, Linear or GitHub issues), whatever the permission mode;
    `guards.askTools` changes the list;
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

</details>

## Develop

```sh
python3 -m unittest discover -s tests       # unit and end-to-end tests of scripts and hooks
claude plugin test panel                    # the panel's tests
python3 scripts/build-agents.py             # agents/ is built from roles/ (CI checks it)
python3 docs/assets/banner.py               # the README banner, light and dark
python3 docs/assets/demo.py --gif           # the README demo (agg and gifsicle)
scripts/leak-guard.sh                       # nothing from a real project may enter the repository
```

To work on quorum itself, load it from a clone:
`claude --plugin-dir ~/code/quorum --plugin-dir ~/code/quorum/panel`. The leak guard reads its
deny-list from `~/.config/quorum/denylist` (or `QUORUM_DENYLIST` in CI), never from the repository.
Enable the git hooks with `git config core.hooksPath .githooks`.

## Status

Phases 0 to 4 and 6 (epics) of the [roadmap](ROADMAP.md) are built. The team is being proven on two
real projects before a first public release.

## License

MIT — see [LICENSE](LICENSE).
