# CLAUDE.md

Instructions for Claude Code working **on** quorum (not with it).

- Answer the maintainer in **French**; write code, docs, prompts and commit messages in **English**.
- Read [ROADMAP.md](ROADMAP.md) first: invariants and decisions are settled there. Reopen one only
  by editing its line and date, with the maintainer's agreement.
- **Invariant 1 above all**: nothing from any real project goes into this repository — not in code,
  examples, tests, docs or commit messages. Examples use a fictional project (`acme`, `ACME-123`,
  `gitlab.example.org`). Run `scripts/leak-guard.sh` before proposing a commit.
- Commits: Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `test:`), subject in the
  imperative. No tool attribution (no `Co-Authored-By` trailer, no "Generated with" line).
- Commit each brick once its tests pass (standing permission, 2026-11-24); push only when the
  maintainer asks.
- Scripts: POSIX-friendly Bash or Python 3 standard library; any third-party dependency is
  declared in the README with its reason.
