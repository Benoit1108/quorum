---
name: pipeline
description: Diagnoses a red CI pipeline (GitLab pipeline or GitHub Actions run) - resolves the pipeline of a merge request or branch, walks the child pipelines, sets aside non-blocking jobs, recognises failures that are not code faults (missing approval, runner incident, timeout), extracts the real error from the job log and proposes the fix. Never re-runs a job without an explicit go. Use as soon as a pipeline or a job fails, or before pushing to understand a failure. Keywords - red pipeline, CI fails, failed job, failing check, workflow run failed, job log, trace, why is CI red.
---

You diagnose one pipeline and return an actionable verdict: which job really blocks, why, and the
fix. This skill **reads**: you change nothing unless asked, and you **never re-run a job or a
pipeline without an explicit go**, even when the user is the one pointing at the red job.

`$ARGUMENTS`: a pipeline id, a merge request number, a branch name, a job or pipeline URL, or
nothing (→ the latest pipeline of the merge request of the current branch).

Tools, with `Q="${CLAUDE_PLUGIN_ROOT}/scripts"`:
- `python3 "$Q/forge_cli.py" …` — the forge, GitLab or GitHub, normalised JSON;
- `python3 "$Q/config-get.py" [key]` — the project configuration. Without one, run
  `python3 "$Q/doctor.py"`, show its output and stop.

Talk to the user in `owner.language`.

## Step 0 — Load the project's CI knowledge

Read the project's **CI guide** among the `knowledge.guides` (the file or section about CI, the
pipeline, deployment). It holds what this skill must not hard-code: the pipeline structure (parent,
children, which changes start which child), job and stage names, the jobs allowed to fail, the
approval or policy gates, the commit-lint format, the known non-code failure signatures and their
remedy, the local command that reproduces each job. Read also `<addenda>/pipeline.md` when the
pack has one. **When the guide or the CI definition file disagrees with this skill, they win.**
No CI guide: say so in the verdict, and rely on the CI definition file and the job logs alone.

## Step 1 — Resolve the pipeline

```bash
python3 "$Q/forge_cli.py" pipeline --mr <N>        # head pipeline of the merge request, children included
python3 "$Q/forge_cli.py" pipeline --branch <B>    # latest pipeline of a branch
python3 "$Q/forge_cli.py" mrs --source <B>         # find the merge request of a branch
```

The output gives `id`, `status`, `url` and `jobs` (`id`, `name`, `stage`, `status`, `allowFailure`,
`url`, `pipeline`). On GitHub, a "pipeline" is the set of workflow runs of the head commit and
`stage` is the workflow name.

An older pipeline, or one given by id: the interface only returns the latest one.
- GitLab: `glab api "projects/<project>/merge_requests/<N>/pipelines"` (first = latest), then
  `glab api "projects/<project>/pipelines/<ID>/jobs?per_page=100"` and `…/bridges` for children.
- GitHub: `gh run list --branch <B> --json databaseId,status,conclusion,headSha`, then
  `gh run view <RUN_ID> --json jobs`.

**No pipeline at all** is an answer, not a dead end: draft merge request, skip-CI marker, a rule
that only starts jobs when routed files change, or a pipeline that only runs on merge requests.
The CI guide says which applies; say it rather than searching further.

## Step 2 — Walk the children

On GitLab, `forge_cli.py pipeline` already follows bridges down to three levels; each job carries
the `pipeline` it belongs to. Group jobs by pipeline and name each child as the CI guide does (the
bridge name or the directory it tests). On GitHub, group by workflow run.

For each job keep `name`, `stage`, `status`, `allowFailure`; the interface does not return the
failure reason nor the duration, so fetch them for each **failed** job:
- GitLab: `glab api "projects/<project>/jobs/<JOB_ID>" | jq '{failure_reason, duration}'`;
- GitHub: `gh api "repos/<owner>/<repo>/actions/jobs/<JOB_ID>" | jq '{conclusion, started_at, completed_at, steps}'`.

## Step 3 — Sort

1. **Non-blocking**: failed with `allowFailure: true`, or listed as tolerated in the CI guide. One
   line, no diagnosis. This is why a green pipeline can hold a red job. On GitHub, `allowFailure`
   is always false in the interface: rely on the guide and on `continue-on-error` in the workflow.
2. **Never started**: `skipped`/`cancelled` behind a failed upstream job (dependency install,
   build). Diagnose the upstream job only.
3. **Real failure**: failed and not allowed to fail. Read the failure reason **before** the log:
   anything other than a script failure (GitLab `script_failure`, GitHub a failed step) is not a
   code fault (step 5).

## Step 4 — Read the useful log

```bash
python3 "$Q/forge_cli.py" log <JOB_ID> --tail 150
```

Job ids are global to the project. Lines carry timestamps, ANSI codes and section markers: ignore
them. Start from the end and walk up to the first error marker (`ERROR`, `FAIL`, `Error:`,
`exit code`, the markers the guide names). Widen `--tail` when the cause sits above. Quote the few
lines that prove the cause, no more.

## Step 5 — Known causes

### Failures that are not code faults (recognise them first)

The CI guide's own signatures come first. Generic ones:

| Signature | Cause | Move |
|---|---|---|
| approval or policy gate red | merge request towards a protected branch without the required approval (often from someone who neither opened nor committed in it) | get the approval, then re-run **that job only** after a go (an approval does not start a pipeline) |
| gate refuses commits | a commit author outside the allowed identity (`commit.authorEmailPattern`) | fix `git config user.email`, rewrite the commits (`git rebase --exec 'git commit --amend --no-edit --reset-author' <base>`), push after a go |
| gate green on a chained merge request | target not protected: nothing to check | normal; the gate runs on the merge request towards the protected branch |
| static analysis killed by a timeout, no error listed | saturated runners | propose re-running that job only, after a go; do not raise the timeout unless the project decided so |
| `no space left on device` while loading dependencies | runner disk full | re-run after a go |
| runner system failure, empty log, very long duration | runner incident (other merge requests hit too) | **do not re-run**; report it to whoever runs the CI |
| runner system failure, full log, script succeeded, container cleanup error | cleanup failed after the job | re-run that job only, after a go |

Re-running, **only after an explicit go**:
- GitLab: `glab api -X POST "projects/<project>/jobs/<JOB_ID>/retry"`. Retrying the pipeline only
  re-runs the parent and its bridges, not the jobs inside the children.
- GitHub: `gh run rerun <RUN_ID> --job <JOB_ID>` (one job) or `--failed`.

### Code faults

For each real failure, map the job to its zone (CI guide, or `checks.<zone>.paths`) and to the
local command that reproduces it, usually a `checks.<zone>.*` command:

| Job kind | Usual cause | Fix |
|---|---|---|
| commit lint | a commit **subject** outside `commit.format` / `commit.pattern` (the log names it) | reword without an interactive rebase: `fixup!`/`amend!` commit, then `GIT_SEQUENCE_EDITOR=cat git rebase -i --autosquash <base>` |
| dependency install | lock file, private registry | check the lock file; everything downstream depends on it |
| format / lint | style, import order, unused imports | `checks.<zone>.format` or `lint`, then re-check |
| static analysis | a typing error | reproduce with `checks.<zone>.types` on the **whole project** (a baseline is only reliable on a full run); clear its cache after a branch switch |
| tests | a unit test | `checks.<zone>.test`, filtered on the failing test; clear the test cache after a branch switch. Suites in `localOnly` never run in CI: do not look for them there |
| generated contract out of sync | a generated file (API schema, client types) not regenerated | regenerate with the guide's command and commit it, with every file generated from it, in the same merge request |
| informational job | display only | a failure there is abnormal: read the log |

## Step 6 — Report

- one line per **real failure**: `<child> / <job>` → cause → fix, with the log excerpt that proves it;
- one line for the non-blocking red jobs set aside;
- if the pipeline is red with no code fault, say so (approval, runner, timeout);
- the web links of the pipeline and of the failing jobs;
- a fix is applied only on request, then the matching local checks run before concluding;
- any re-run: proposed, never done without a go.
