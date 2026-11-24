# quorum

A team of Claude Code agents that carries a ticket from refinement to merge request — and
**accepts nothing on the word of a single agent**. Every report is a claim: the lead re-runs the
tests, the static analysis and the diff before the next step, and two human checkpoints frame the
work (the refined ticket, then the delivery).

> Status: under construction (phase 0). Nothing is usable yet. See [ROADMAP.md](ROADMAP.md).

## How it is built

| Layer | Form | Role |
| --- | --- | --- |
| Orchestration | the `/quorum` command | announces the route, calls the roles, verifies their work, talks to you |
| Roles | subagents | analyst, tester, backend, frontend, ux, a11y, security, reviewer, shipper |
| Guards | hooks | what must never happen is blocked by code, not by a prompt |
| Archive | local files | state, steps, journal and metrics of every ticket, validated against a schema |
| Panel | a mod | **reads** the archive and shows it next to the chat; it drives nothing |
| Adapters | per tool | forge (GitLab, GitHub), tracker (Jira, none), stack profiles |
| Project pack | your files, outside this repo | configuration, knowledge (guides, rules, decisions), per-role addenda |

This repository holds no host, no project key, no token and nobody's name. Everything that
identifies a project lives in its pack.

## License

MIT — see [LICENSE](LICENSE).
