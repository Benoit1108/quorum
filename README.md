<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img alt="quorum: frame, refine, your go, build, review, your go, ship" src="docs/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-57ab5a?style=flat-square"></a>
  <a href="https://docs.claude.com/en/docs/claude-code/plugins"><img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-b083f0?style=flat-square"></a>
  <img alt="GitLab and GitHub" src="https://img.shields.io/badge/forge-GitLab%20%C2%B7%20GitHub-e275ad?style=flat-square">
  <a href="CHANGELOG.md"><img alt="Version 1.1.0" src="https://img.shields.io/badge/version-1.1.0-daaa3f?style=flat-square"></a>
</p>

<p align="center">
  <b>A team of Claude Code agents that takes a ticket to a merge request.</b><br>
  The lead re-runs every test and check a role reports. You approve twice: the criteria, then the delivery.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#the-team">The team</a> ·
  <a href="#safety-what-runs-on-your-machine">Safety</a> ·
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
      <h3>Every claim re-run</h3>
      Tests pass? The lead runs them again. Lint clean? Again. Nothing moves on a report alone, and
      every check is journaled.
    </td>
    <td width="50%" valign="top">
      <h3>You approve twice</h3>
      First the numbered criteria, then the commits and the merge request draft. Nothing leaves your
      machine without your go.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Everything on record</h3>
      One folder per ticket: state, journal, every role's report. Stop today, resume tomorrow; a panel
      beside the chat shows it live.
    </td>
    <td width="50%" valign="top">
      <h3>Guards, not promises</h3>
      Hooks refuse a commit on a protected branch or a role that commits. Tracker writes always ask.
      Reviews stay drafts.
    </td>
  </tr>
</table>

## Quick start

**1. Install** the team and its panel:

```sh
claude plugin install quorum --marketplace Benoit1108/quorum
```

**2. Describe your project** once (forge, tracker, checks per zone of the code): copy
[`config.example.yaml`](config.example.yaml) to `.quorum/config.yaml` in your project and fill it in.

**3. Run a ticket**, in Claude Code from your project:

```text
/quorum-doctor
/quorum ACME-123
```

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/flow-dark.svg">
    <img alt="How quorum works. Refine: the lead frames the ticket, the analyst refines it into numbered criteria, you give your go. Deliver: the tester writes failing tests first, backend and frontend build, the reviewer reviews, you give your go, the lead ships the merge request. Human review comes back as rework. The lead re-runs the claims of every step." src="docs/assets/flow-light.svg" width="100%">
  </picture>
</p>

A role that reports green tests with red ones, edits files outside its brief or leaves its role is
sent back, and the journal says so.

<details>
<summary><b>Under the hood</b>: command, roles, skills, hooks, archive, panel, adapters</summary>
<br>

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

</details>

## The team

| Step | Role | Job |
| --- | --- | --- |
| **Refine** | `analyst` | refines the ticket into numbered, testable criteria |
| **Build** | `tester` | writes failing tests from the criteria, before the code |
| | `backend` | implements until the tests pass, existing patterns first |
| | `frontend` | builds the screen once the API contract is frozen |
| **Check** | `ux` | states, wording and journeys against the design system |
| | `a11y` | keyboard, focus, names, contrast |
| | `security` | tenant isolation, permissions, uploads, each point proven |
| | `reviewer` | reviews the diff cold, against your rules |
| **Ship** | `shipper` | atomic commits and the merge request draft |

The lead is your own session, on the strongest model available: it checks the others' work. Models
are set per role in the project's configuration (default: Opus, Sonnet for `ux`, `a11y` and
`shipper`).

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

### Epics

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

```text
/quorum-doctor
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

This repository holds no host, no project key, no token and nobody's name: everything that
identifies a project lives in its pack.

</details>

## Safety: what runs on your machine

Read this before installing. A plugin runs with your permissions.

<details>
<summary><b>Hooks, sessions, network, writes and secrets</b>, in full</summary>
<br>

- **Hooks run on every session** of a configured project, as Python scripts:
  - before each shell command, `guard_git.py` reads the command and may **refuse** it (commit or push on
    a protected branch, force push without lease, amend during a rebase, tool attribution, a role that
    tries to commit or push); it never runs the command itself;
  - before a role edits or writes a file, `guard_paths.py` may **refuse** it: no role changes a check
    configuration or baseline (phpstan, linters, formatters), and only the tester changes an existing
    test (`guards.protectedPaths`, `guards.testPaths`); the lead and you are never limited;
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

## Requirements

- Claude Code with plugin support; the panel needs a version with mods (everything else works
  without it).
- Python 3.11+ with pip. quorum installs its two libraries (PyYAML, jsonschema) itself, once, at the
  first session start, in `~/.local/share/quorum/pylib`.
- `git`, and the CLI of your forge, authenticated: `glab` for GitLab, `gh` for GitHub.
- Optional: `notify-send` for desktop notifications; `npx` and `codium`/`code` for the guides'
  preview style; `npx` for browser checks (Playwright).

## Develop

```sh
python3 -m unittest discover -s tests       # unit and end-to-end tests of scripts and hooks
claude plugin test panel                    # the panel's tests
python3 scripts/build-agents.py             # agents/ is built from roles/ (CI checks it)
python3 docs/assets/banner.py               # the README banner, light and dark
python3 docs/assets/demo.py --gif           # the README demo (agg and gifsicle)
python3 docs/assets/flow.py                 # the How it works diagram, light and dark
python3 scripts/tokens.py ACME-123          # tokens spent on a ticket, per role
python3 scripts/metrics.py --since 2026-12-01  # per ticket: failed checks, work sent back, review loops, answers
scripts/leak-guard.sh                       # nothing from a real project may enter the repository
```

To work on quorum itself, load it from a clone:
`claude --plugin-dir ~/code/quorum --plugin-dir ~/code/quorum/panel`. The leak guard reads its
deny-list from `~/.config/quorum/denylist` (or `QUORUM_DENYLIST` in CI), never from the repository.
Enable the git hooks with `git config core.hooksPath .githooks`.

## Status

**1.1.0.** In daily use on real tickets, rework rounds and epics, with GitLab and Jira. The GitHub
pull-request path is built and tested, and waits for its first real ticket ([roadmap](ROADMAP.md)).
Changes: [CHANGELOG](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
