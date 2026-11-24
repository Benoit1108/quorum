# Writing and keeping a project's knowledge

A pack's guides are the source of truth of the roles: **what is wrong costs more than what is
missing.** This page says how to write them, how to make them used, and how to keep them true.

## Principles

1. **Nothing invented.** Every statement comes from the code (`file:line`), a ticket, a page or a
   query. Otherwise it goes to "Open questions".
2. **The code decides.** Older documentation and wiki pages are evidence, not truth: a gap is noted,
   and the maintainer's answer settles it.
3. **Read, never copy client data.** Technical ids and interface labels are fine.
4. **Document, do not repair.** A bug found while writing becomes a pitfall to know, not a ticket.
   Security findings go to whoever owns security, in a note of their own.
5. **Dense.** Tables, full paths from the repository root. Header: "Read when" (the situations, and
   the code paths that should make you think of this guide), then "Checked on <date> at <sha>".

## Two templates

| Guide | Template |
| --- | --- |
| A visible **module** of the product | `knowledge/templates/module-guide.md` |
| A transverse **mechanism** (permissions, storage, exports, flags…) | `knowledge/templates/mechanism-guide.md`. It becomes **the** reference of its subject: module guides link to it instead of copying |

Each module guide gets a **path-scoped rule** (`knowledge/templates/rule.md`) in `knowledge.rules`: it
points to the guide and its main pitfalls as soon as a file of the module is touched. That is what makes
a guide used; the SessionStart hook keeps the rules copied into the repository.

## Producing a set of guides

1. **A frozen working copy**: `git worktree add --detach <dir> origin/<base>`, read by every writer,
   removed at the end.
2. **One writer per module**, in parallel, with the template. Each returns its questions, the gaps
   between sources, and the transverse subjects that cost it time.
3. **Mechanism guides** written from those transverse subjects.
4. **Independent verification** of risky statements (permissions, security) by another writer, then
   by the lead in the code.
5. **Integration pass**: duplicates replaced by links, older guides corrected, links checked, rules
   written, `scripts/rules_sync.py` run.
6. **Questions to the maintainer**, grouped and numbered; their answers are integrated and settled
   questions leave "Open questions".
7. **Checking on screen** when the product can run locally: headless browser, one session per writer,
   impersonated profiles, **no write in the application**. A gap caused by the local branch is noted,
   not corrected.

## Keeping it true

- `scripts/verify_knowledge.py` checks that every path a guide cites exists on the reference revision
  and that every `file:line` fits. Run it now and then, and before trusting an old guide.
- A dead path: find the file again (`git log --follow`, `git log -S`), fix it, update "Checked on".
- A lesson learned on a ticket goes into the guide of its subject — never into a personal memory or a
  shared instructions file.
- `scripts/install-preview-style.sh` gives the guides a readable look in the editor's Markdown
  preview, at no cost for the agents.
