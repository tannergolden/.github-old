<!--
title: '🚨 CI FAILURE'
description: 'How the CI Failure workflow tracks a workflow failing on a long-lived branch in one issue: what it reads to decide, when it opens, updates, closes or leaves the issue, how a caller must call it, and what each message means. Read it when you land on its issue or its run, or before you call the workflow or change it.'
type: reference
keywords: [ci failure, tracking issue, failing branch, long-lived branches, push caller, re-run, needs, issue label]
-->

<!-- markdownlint-disable MD041 -->

<div align="center">

# 🚨 CI FAILURE

<a name="top"></a>

**Tracks a workflow failing on a long-lived branch in one issue, open until a run shows it fixed.**

_The run that finds the failure opens the issue, and the run that shows it fixed closes it._

</div>

---

## 💡 What It Does

CI Failure, [`ci-failure.yml`](../../.github/workflows/ci-failure.yml), holds one job,
**CI failure**, which tracks a workflow failing on a [long-lived branch][long-lived] in one issue
labeled `ci: failure`, as [Repository Labels][ci-label] sets. The issue asks whoever merged the
change to fix it or revert it, as [When A Check Fails][when-fails] sets out.

- **The first failed run** opens the issue, and lists the jobs that failed.
- **Each later failed run** adds itself to the issue in a comment.
- **The first passing run** closes the issue. A re-run that passes at a commit that failed leaves
  it open instead, since a check may be flaky.

It runs only on a push, so it keeps a file of its own, as
[Grouping Shared Jobs By Event][grouping] sets out. In this repository, the
[📤 Push](../../.github/workflows/.github-push.yml) caller, the only caller that calls it, runs it
as its last job, with no inputs, as [Callers](../references/Callers.md) shows. So does
[Integration](../../.github/workflows/.github-integration.yml), this repository's own workflow
for its lint and test. Another repository also calls it last in each workflow of its own that runs
on a push to a long-lived branch, such as the one that runs its lint, test and build, as
[Calling It](#-calling-it) sets out.

---

## 🔧 The Jobs

### CI Failure

The `track` job runs one step, which reads the run it belongs to, then opens, updates or closes the
tracking issue. It runs on a push to a branch, unless the run was cancelled. On any other event,
such as a pull request or the schedule, and on a pushed tag, the job is skipped. So a pull request
from a fork or from Dependabot never runs it. A promotion that merges lands on its long-lived
branch, and is tracked like any other change there.

It tracks only the branches `long-lived-branches` names, each matched exactly. On any other branch,
it says the branch is not tracked, makes no call to GitHub, and passes.

To decide, it reads the jobs of its own run attempt, each with its result. It leaves out its own
entry, which is still running, by the check run that `job.check_run_id` gives. It sorts the others:

- **Failed**: a job that ended in `failure` or `timed_out`. One failed job settles that the branch
  fails, even when a fail-fast matrix cancelled the rest. With no such job, one that ended in
  `cancelled` counts as failed, since GitHub ends a job that runs past its `timeout-minutes` that
  way. A job that gave way to another run in its concurrency group ends the same way, so it counts
  too, and the next run that passes on its first attempt closes the issue.
- **Did not finish**: a job that has no result yet. With no failed job beside it, the run cannot
  tell whether the branch passes, and leaves the issue as it is.
- **Passed**: a job with any other result, such as `success`. The branch passes when no job failed
  and every job finished.

The 📤 Push caller cancels no run, so runs on one branch can overlap or finish out of order. Only
the workflow's newest push run on the branch says whether the branch passes, so only that run
changes the issue. Any other run, a re-run of an older one included, leaves the issue to it.

It finds the tracking issue by its title, ``🐛 <workflow> is failing on `<branch>` ``, among the open
issues it opened itself, as `github-actions[bot]` with the run's token. `<workflow>` is the caller's
name without an emoji at its start, so 📤 Push gives Push. An issue or pull request anyone else opens
with that title is left alone.
When the label `failure-label` names exists, it lists only the open issues that carry it. When the
label is missing, the issue it opens goes without it, so it lists every open issue. Then:

- **On a failure with no issue open**, it opens one, laid out as a [Bug Report][workflow-issues]. The
  issue names the commit and its author, and links the run. It lists each failed job with the step
  that failed and the end of its log, for up to 50 jobs and five logs. It links the last run that
  passed and what changed since, and says how to reproduce the failure and when the issue closes. It
  carries the label `failure-label` names, `type: bug`, `priority: high` and `status: ready`, each if
  the repository has it, and the type Bug. Its [fields][types-fields] are optional.
  A person who owns the repository is assigned it.
  Where GitHub gives no log or no earlier run, the issue says so and opens all the same.
- **On a failure with the issue open**, it comments `It failed again at <sha>`, with a link to the
  run and the jobs that failed. A re-run finds its run's link already in the issue, or in a comment
  the job wrote on it, and adds no second one. A link to the run in anyone else's comment does not
  count. With more than one such issue open, it comments on the first listed. It also turns the
  issue's Frequency from Once to Every time, since a pass would have closed the issue.
- **On a pass**, it comments `<workflow> passes again on <branch> at <sha>` on each such issue, with
  a link to the run, and closes it as completed. With none open, it says there is nothing to close.
- **On a pass in a re-run**, when the issue, or a comment the job wrote on it, names the commit as
  one that failed, it comments `<workflow> passes on <branch> at <sha> only on a re-run` on each
  such issue, with the attempt and a link to the run, and leaves it open. A re-run diagnoses a
  failed check, never fixes it, as [When A Check Fails][when-fails] sets out, and a check that
  fails and then passes on the same commit may be flaky, so the issue's Frequency becomes Sometimes.
  A comment anyone else writes does not count. The next run that passes on its first attempt closes the issue.

An issue renamed or closed by hand is no longer found, so the next failure opens another. Once the
label exists, an issue without it is not found either, such as one opened while the label was
missing, until someone labels it. In a repository with issues turned off, the job touches no issue,
and passes. On a failure it warns, as [Coping With Every Repository][coping] sets out, and the
summary still says what it found.

Tracking a failure never fails the job: it passes, marked ⚠️. It fails when it cannot find its own
entry among the run's jobs, since it would then read itself as unfinished and never close the
issue. It also fails when a call to GitHub fails, one that reads a label included, unless
that one gets a 404, which means the label is missing: it then opens the issue without it, and
without `failure-label` lists every open issue. Either way, it says why in the log and the summary.

Its run summary opens with `CI failure:` and the outcome, after an icon: ✅ the branch passes,
🔁 it passes only on a re-run of a commit that failed, ⚠️ jobs failed, ⏸️ it cannot tell whether
the branch passes, ⏭️ a newer run decides, ➖ the branch is not tracked, ❌ it could not finish. A
line then says what the run did to the issue, or why it left it. The **Branch**, **Commit** and
**Run attempt** follow. Once it has read the run, a **Jobs** table gives each other job and its
result. The table stops at 50 rows, then says `…and <n> more, listed in the log.`, and the log
lists every job. A job's name shows as code, so it cannot add a link, a mention or HTML, and the
log lists the names with workflow commands stopped.

---

## 🎛️ Inputs & Outputs

Every input is optional, and a caller passes one under `with:`. No configuration file changes the
job. The `failure-label` input names a label that must already exist: the
[settings workflow](../operations/Repository-Settings-Workflow.md) creates each shared label a
repository lacks. Keep `long-lived-branches` in step with the branches the caller's push runs on.

<!-- generated by tests/doc_blocks.py from ci-failure.yml: inputs -->

| Input                 | Type   | Default                                       | Description                                                                                          |
| :-------------------- | :----- | :-------------------------------------------- | :--------------------------------------------------------------------------------------------------- |
| `failure-label`       | string | `ci: failure`                                 | The label the tracking issue carries. It is added only if it already exists. Empty is not supported. |
| `long-lived-branches` | string | `Experimental, Development, Preview, Release` | Comma-separated branches whose failures are tracked. Empty tracks none.                              |

<!-- end of generated block -->

<!-- generated by tests/doc_blocks.py from ci-failure.yml: outputs -->

It sets no outputs.

<!-- end of generated block -->

---

## 🔐 Permissions

The job asks only for what the table below shows, and the calling job grants the same, as
[The Universal Rules][rules] set out. It works with the run's own token, and no secret. It runs only
on a push, never on a pull request, so a pull request from a fork or from Dependabot never starts
it.

<!-- generated by tests/doc_blocks.py from ci-failure.yml: jobs -->

| Job        | ID      | Asks for                                                                                                                       |
| :--------- | :------ | :----------------------------------------------------------------------------------------------------------------------------- |
| CI failure | `track` | `actions: read`: read the results of this run's other jobs<br />`issues: write`: open, comment on and close the tracking issue |

<!-- end of generated block -->

---

## 📞 Calling It

A repository calls it from its 📤 Push caller, `push.yml`, and from each workflow of its own that
runs on a push to a long-lived branch, as [Required Checks][required-checks] sets out. Each calls it
at a release's version tag, as [Pinning A Release][pinning] sets out. It needs no input. This is the
calling job, and its name is the first half of the check's name, `ci-failure / CI failure`:

<!-- generated by tests/doc_blocks.py from ci-failure.yml: calling-job -->

```yaml
jobs:
  ci-failure:
    name: ci-failure
    permissions:
      actions: read # read the results of this run's other jobs
      issues: write # open, comment on and close the tracking issue
    uses: tannergolden/.github/.github/workflows/ci-failure.yml@<version>
```

<!-- end of generated block -->

Add these keys to it, as [What A Caller Holds][caller] sets out, so it runs last, whatever the other
jobs' results. In this repository's 📤 Push caller, its `needs:` names `baseline-checks` and
`content-checks`, and in Integration, `test` and `lint`.

- **`needs:`, naming every other job in its workflow.** A job left out may still be running when
  CI failure reads the run. With no failure yet, the run then cannot tell whether the branch passes,
  and leaves the issue as it is.
- **`if: always()`.** Without it, a failure in a job it needs skips it, so no failure opens an
  issue.

In a workflow of the repository's own, the issue it opens takes that workflow's name, such as
``🐛 Integration is failing on `Development` ``. On any event but a push, the job is skipped, so
call it from no other caller. A workflow of the repository's own that runs on pull requests too lists it on
each as one skipped check, which no ruleset requires.

---

## 🧯 Troubleshooting

| The run says                                                                                                          | Because                                                                                                                                                           | Do this                                                                                                                                                                                                       |
| :-------------------------------------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| ``🐛 <workflow> is failing on `<branch>` ``, or a comment that starts `It failed again at <sha>`                      | A job failed or ran past its time limit in the newest push run on that branch, and the issue or comment lists it                                                  | Open the run it links, then fix the change or revert it, as [When A Check Fails][when-fails] sets out. The page for the check's first half, such as [Baseline Checks](Baseline-Checks.md), says how to fix it |
| `<workflow> passes on <branch> at <sha> only on a re-run`, and `<branch> passes only on a re-run` in the summary      | A re-run passed at a commit the issue names as failed, so a check may be flaky. The issue stays open                                                              | Open the run the issue links, and find the check that failed in its earlier attempt. Fix it, as [Flaky Tests][flaky] sets out. The next run that passes on its first attempt closes the issue                 |
| `This job cannot find its own entry among the run's jobs, so it cannot tell whether the others have finished: <why>.` | `<why>` says `job.check_run_id is empty`, or that no job of the run has the check run it gives. The job fails rather than read itself as unfinished               | Run the job again. The issue stays as it was until a run gets past this                                                                                                                                       |
| `gh api <method> <path> failed: <error>`, and `The call <method> <path> failed: <error>` in the summary               | GitHub answered one of the job's calls with an error, such as an `HTTP 403`, so the job stopped and failed. When gh writes no error, `<error>` is `exit code <n>` | Read GitHub's answer in the error, fix its cause, and run the job again                                                                                                                                       |
| `This repository has issues turned off, so no issue tracks the failure of <jobs>.`                                    | The repository has issues turned off, so the job tracks nothing, and passes                                                                                       | Fix the jobs it names. Turn issues on, as [Features][features] sets, so the next failure is tracked                                                                                                           |
| `The label '<label>' does not exist here, so the issue opens without it.`                                             | The repository has no label by the name `failure-label` gives, so the issue opened without it. The job passes                                                     | Run the [settings workflow](../operations/Repository-Settings-Workflow.md), which creates each shared label a repository lacks, then label the open issue by hand, so the next run finds it                   |
| `#<number> has no type, since GitHub did not take it: <answer>`                                                       | A call to GitHub for the issue's [type][types-fields] failed. The issue is open, and the job passes                                                               | Read GitHub's answer, then set the type on the issue by hand                                                                                                                                                  |
| `Left the tracking issue as it is: <jobs> did not finish, so this run cannot tell whether <branch> passes.`           | A job had not finished when the job read the run, and none failed                                                                                                 | Add the job it names to the calling job's `needs:`, so CI failure runs after it                                                                                                                               |
| `Left the tracking issue as it is: <url> is a newer run on <branch>, so it decides whether the branch passes.`        | A newer push run of the workflow is on the branch, and only the newest changes the issue                                                                          | Read the newer run, which the line links                                                                                                                                                                      |
| `<branch> is not a long-lived branch, so its failures are not tracked.`                                               | `long-lived-branches` does not name the branch, matched exactly                                                                                                   | Add the branch to `long-lived-branches`, if its failures should be tracked                                                                                                                                    |
| The job shows as skipped                                                                                              | The run is not a push to a branch, such as a pull request's, or was cancelled. Or a job it needs failed, and the calling job lacks `if: always()`                 | Nothing on a pull request: no ruleset requires it. Otherwise, call it only from workflows that run on a push, with `needs:` and `if: always()`, as [Calling It](#-calling-it) sets out                        |

---

## 🔗 See Also

<!-- see also: picked from the pages, so write a link of your own above this block -->
<!-- picked for 2026, quarter 4: turn 1 -->

_Related pages in this repository, picked automatically. Up to four show at a time, and they
change every three months._

[Repository home](https://github.com/tannergolden/.github) · [Distribution index](README.md)

- [Callers](../references/Callers.md): Each of this repository's callers.
- [Labels](../references/Labels.md): Each shared label, with the form, workflow or script that sets,
  removes or reads it, on...
- [Calling The Workflows](Calling-The-Workflows.md): How another repository on the account calls the
  universal workflows.
- [Repository Settings Workflow](../operations/Repository-Settings-Workflow.md): How the Settings
  workflow brings every repository the account owns...

<!-- end of generated block -->

[types-fields]: ../references/Issue-&-Discussion-Forms.md#-issue-types--fields
[workflow-issues]: ../references/Issue-&-Discussion-Forms.md#-issues-a-workflow-opens
[when-fails]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Continuous-Integration-&-Delivery.md#when-a-check-fails
[required-checks]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Continuous-Integration-&-Delivery.md#required-checks
[flaky]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Testing-Strategy.md#-flaky-tests
[ci-label]: https://github.com/tannergolden/standards/blob/HEAD/docs/references/Repository-Labels.md#continuous-integration
[long-lived]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Branching-Strategy-&-Workflow.md#-the-long-lived-branches
[features]: https://github.com/tannergolden/standards/blob/HEAD/docs/operations/Repository-Settings.md#-features
[rules]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md#-the-universal-rules
[coping]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md#coping-with-every-repository
[grouping]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md#grouping-shared-jobs-by-event
[caller]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md#what-a-caller-holds
[pinning]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md#pinning-a-release

---

<div align="center">

**One issue tracks the failure, and the first run that shows it fixed closes it.**

[↑ Back to Top](#top)

<br />

Built with ❤️ by [@tannergolden](https://github.com/tannergolden).

</div>
