---
name: tracker
description: Read and update the project's ticket tracker (Jira through the session's Atlassian connector, GitHub Issues through gh, or none) with one vocabulary - read a ticket and its history, list an epic's tickets, digest its description, draft and send a comment, move it, link two tickets, draft a follow-up. Every write is shown first and sent only after the user's go. Use whenever the lead or a skill needs the tracker.
---

The tracker is named by the configuration: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config-get.py" tracker`
gives `kind` (`jira`, `github`, `none`), `site`, `keyPattern` and `linkTypes`. A key that does not match
`keyPattern` is refused: never guess a key.

## Absolute rules

- **Reading is free; every write is shown to the user first and sent only after their go**: comment,
  transition, link, new ticket, field change. Show the exact text that will be sent.
- Never copy client data read elsewhere (remote environments) into a ticket: technical ids, file
  names, dates and shapes only.
- No tool attribution in anything sent.
- A write that fails is **not retried**: you do not know whether it landed. Read the ticket back and
  say what you see.

## Operations

| Operation | Jira (`kind: jira`) | GitHub Issues (`kind: github`) |
| --- | --- | --- |
| An epic's tickets | the connector's JQL search with `tracker.children` (default `parent = {key}`), fields summary, status, issue type, links | `gh api repos/<forge.project>/issues/<n>/sub_issues` |
| Read a ticket | the connector's issue read tool (cloud id = `site`), description as markdown, with links, epic/parent, comments | `gh issue view <n> -R <forge.project> --json title,body,labels,comments,state` |
| Earlier tickets on the same object | the connector's JQL search: `text ~ "<id>"`, ordered by date | `gh search issues "<id>" --repo <forge.project>` |
| Comment | the connector's add-comment tool | `gh issue comment <n> --body-file <file>` |
| Move (transition) | list the transitions first, then apply the one whose name matches; never guess an id | labels or `gh issue close` / `reopen`, as the project's workflow guide says |
| Link two tickets | the connector's link tool with the **local** type name from `linkTypes` (for example `linkTypes.blocks`; instances can be translated) — list link types when in doubt | a line "Blocked by #n" in the body, or a task list |
| New ticket (follow-up) | the connector's create tool: project, type, summary, description | `gh issue create --title … --body-file …` |

`kind: none`: there is no tracker. The ticket's text is what the user pastes; store it in the subject
directory (`steps/00-ticket.md`) and skip every write.

## Description digest

After the refinement, record the digest of the ticket's description in the archive:

```bash
printf '%s' "$DESCRIPTION" | python3 "${CLAUDE_PLUGIN_ROOT}/scripts/archive.py" digest
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/archive.py" set <KEY> --digest sha256:…
```

Before development and before shipping, compute it again: a different digest means the ticket moved
under the team, and the refinement may be stale — tell the user before going on.

## Formats

- Jira descriptions with checkboxes break when sent as markdown through some connectors: send them in
  the format the connector documents for rich content (ADF) when the text has task lists.
- Keep comments short: what was found, what was done, what is left, with technical ids only.
