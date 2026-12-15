# Roadmap

Source of truth for decisions and phases. A decision changes explicitly — edit the line and the
date — never by drift.

## Invariants

1. **Nothing project-specific in this repository.** No company, product, host, project id, ticket
   key, colleague name or private command. Enforced by `scripts/leak-guard.sh` in a pre-commit
   hook and in CI; the deny-list itself lives outside the repository.
2. **A report is a claim, not a proof.** The lead re-runs what a role declares (tests, static
   analysis, diff) before moving on.
3. **Two human checkpoints**: the refined ticket, then the delivery. Plus a review phase for human
   comments on the merge request.
4. **The command writes, the panel reads.** The mod never writes, runs a process or reaches the
   network.
5. **Deterministic rules live in code** (hooks, scripts, schema); prompts keep the judgement.
6. **Configuration over templates**: prompts name configuration keys (`checks.back.types`), the
   orchestrator resolves them.
7. Repository, docs and prompts in English; the team speaks the language of `owner.language`.

## Decisions (2026-11-24)

| Topic | Decision |
| --- | --- |
| Name | `quorum`; neutral roles in the plugin namespace (`quorum:analyst`, …) |
| Configuration | YAML, validated by `schema/config.schema.json` |
| Project addenda | read at run time: the orchestrator passes the role addendum path in the brief |
| Forges | GitLab and GitHub from v1 (quorum develops itself on GitHub) |
| Archive | outside projects: `~/.local/share/quorum/<project>/` |
| Visibility | private first; public once it runs on two projects without leak. **Changed 2026-12-15**: public at 1.0, after a leak audit of the whole history (blobs, paths, messages), the second project's ticket following |
| License | MIT |

## Phases

Each phase ends with a real ticket run through the new piece; until then the previous setup stays
plugged in.

| # | Phase | Done when | Status |
| --- | --- | --- | --- |
| 0 | Ground: repository, CI, leak guard, configuration schema | the empty repository passes its CI, leak guard included | done 2026-11-24 |
| 1 | Plugin skeleton: configurable hooks, archive, panel, doctor | a ticket is journaled and shown by the plugin with guards active | done 2026-12 (every real ticket since late November) |
| 2 | Generic roles and orchestration (route, checkpoints, review phase, verification) | a full ticket passes with no regression in its metrics | done 2026-12 (about a dozen real tickets delivered, rework rounds included) |
| 3 | Forge (GitLab, GitHub) and tracker (Jira) adapters | a merge request and a pull request are opened, followed and reworked through the adapters only | GitLab and Jira done on real merge requests and reworks; the GitHub pull request comes with phase 5 |
| 4 | Knowledge layer: guide templates, method, path verifier, preview style, rule installer | the verifier runs on a pack's guides and the doctor sees them | done 2026-11-24 (verifier on a real pack: 2313 paths, doctor sees rules in sync) |
| 5 | Second project, then public | a ticket passes on a second project without touching the core | second project packed 2026-11-24 (trunk-based, GitHub); public switch brought forward to 1.0 (2026-12-15); its real ticket still to run |
| 6 | Epics: a parent subject, its order, one background lead session per ticket ([design](docs/design/epics.md)) | an epic of three tickets runs to three merge requests with one summary each | two real epics run, the second (2 tickets) without a lost question, relay findings fixed ([status](docs/design/epics.md)); the three-ticket epic still to run |
