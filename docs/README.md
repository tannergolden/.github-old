<!--
title: '📚 DOCUMENTATION'
description: 'Every page about how this repository works, grouped by the part of the work it covers, with where to start for a task. Read it to find the page you need.'
type: index
keywords: [table of contents, documentation map, where to start]
-->

<!-- markdownlint-disable MD041 -->

<div align="center">

# 📚 DOCUMENTATION

<a name="top"></a>

**Every page about how this repository works, and what each one covers.**

_How each part works here, and which standard says why._

</div>

---

## 💡 How To Read These

These pages say how this repository works, and link to the
[standards](https://github.com/tannergolden/standards/blob/HEAD/docs/README.md) behind them instead of repeating them.

The index below has a section for each folder, written from what each page says of itself. To change
a row, change the page it comes from.

---

## 🧭 Where To Start

| To                                                               | Read                                                                                    |
| :--------------------------------------------------------------- | :-------------------------------------------------------------------------------------- |
| Bring every repository's settings in line                        | [Repository Settings Workflow](operations/Repository-Settings-Workflow.md)              |
| Release this repository, or move a repository to one             | [Versioning & Rollout](distribution/Versioning-&-Rollout.md)                            |
| See what runs on an event, and what it is granted                | [Callers](references/Callers.md)                                                        |
| Call the universal workflows from a repository                   | [Calling The Workflows](distribution/Calling-The-Workflows.md)                          |
| Change a universal workflow, or add one                          | [Changing A Universal Workflow](distribution/Changing-A-Universal-Workflow.md)          |
| Fix a check that failed, such as `baseline-checks / Secret scan` | The page for its first half, such as [Baseline Checks](distribution/Baseline-Checks.md) |
| Look into a question, or recheck an answer                       | [Research](research/README.md)                                                          |

---

<!-- documentation index: written from the pages, so change a page and not this block -->

## ⚖️ Decision Records

The decisions that shaped this repository, and why each was made. [Decision Records index](adrs/README.md)

---

## 🚚 Distribution

How what this repository holds is checked, released and taken up. [Distribution index](distribution/README.md)

| Document                                                                       | Covers                                                                                                                                                                                                                             |
| :----------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Baseline Checks](distribution/Baseline-Checks.md)                             | How the Baseline Checks workflow scans for credentials, lints the workflows and checks the hygiene of a repository                                                                                                                 |
| [Calling The Workflows](distribution/Calling-The-Workflows.md)                 | How another repository on the account calls the universal workflows                                                                                                                                                                |
| [Changing A Universal Workflow](distribution/Changing-A-Universal-Workflow.md) | How to change a universal workflow in this repository                                                                                                                                                                              |
| [CI Failure](distribution/CI-Failure.md)                                       | How the CI Failure workflow tracks a workflow failing on a long-lived branch in one issue                                                                                                                                          |
| [Content Checks](distribution/Content-Checks.md)                               | How the Content Checks workflow runs Prose lint, License check and Merge conflict on each pull request and push                                                                                                                    |
| [Dependency Review](distribution/Dependency-Review.md)                         | What the Dependency Review workflow checks on a pull request, what fails it, when it runs and what its run summary shows                                                                                                           |
| [Pull Request Checks](distribution/Pull-Request-Checks.md)                     | How the Pull Request Checks workflow judges each pull request                                                                                                                                                                      |
| [Pull Request Triage](distribution/Pull-Request-Triage.md)                     | How the Pull Request Triage workflow sizes and labels each pull request and notes the version each promotion or hotfix leads to                                                                                                    |
| [Release](distribution/Release.md)                                             | What the Release workflow checks on a pushed version tag, the GitHub release it drafts and how its notes are grouped, its outputs, and what its run summary shows                                                                  |
| [Versioning & Rollout](distribution/Versioning-&-Rollout.md)                   | What a release of this repository holds and what reaches every repository without one, how the breaking-change check catches a change that could break a caller, how a release is cut, and how each repository moves to it or back |

---

## 🌱 Introduction

What to know before working on this repository. [Introduction index](introduction/README.md)

---

## 🔧 Operations

What keeps running between changes, and how to look after it. [Operations index](operations/README.md)

| Document                                                                   | Covers                                                                                                                                                                                                             |
| :------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Branch Cleanup](operations/Branch-Cleanup.md)                             | How the Branch Cleanup workflow deletes the branch of a pull request closed without merging                                                                                                                        |
| [Daily Upkeep](operations/Daily-Upkeep.md)                                 | How the Daily Upkeep workflow hands answered items back to triage, warns about and closes items left waiting on their authors, and lays out each bot pull request in the template                                  |
| [Discussion Posts](operations/Discussion-Posts.md)                         | How the Discussion Posts workflow announces each release, points a question asked as an issue to Q&A, sums up the month and closes the posts that are done                                                         |
| [Documentation Upkeep](operations/Documentation-Upkeep.md)                 | How the Documentation Upkeep workflow keeps the index, the related links, the License section of the README and the status notices in step with the pages, and finds links to other repositories that lead nowhere |
| [Issue Status](operations/Issue-Status.md)                                 | How the Issue Status workflow keeps each issue's status label true as the pull requests that close it move                                                                                                         |
| [Repository Settings Workflow](operations/Repository-Settings-Workflow.md) | How the Settings workflow brings every repository the account owns in line with the settings standards                                                                                                             |

---

## 📖 References

What each part holds, what reads it, and why it is there. [References index](references/README.md)

| Document                                                           | Covers                                                                                                                                                              |
| :----------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [Callers](references/Callers.md)                                   | Each of this repository's callers                                                                                                                                   |
| [Community Health Files](references/Community-Health-Files.md)     | Each default file this repository serves to the account's repositories                                                                                              |
| [Issue & Discussion Forms](references/Issue-&-Discussion-Forms.md) | Each issue form, discussion category form and the vulnerability report form this repository serves                                                                  |
| [Labels](references/Labels.md)                                     | Each shared label, with the form, workflow or script that sets, removes or reads it, on what event, and how the settings workflow keeps the set in every repository |
| [Scripts](references/Scripts.md)                                   | Each script in .github/scripts                                                                                                                                      |

---

## 🔬 Research

What was looked into, what was found, and when it was last checked. [Research index](research/README.md)

---

## 📐 Technical

How this repository is built, and how its parts fit together. [Technical index](technical/README.md)

<!-- end of generated block -->

---

## 🔗 See Also

<!-- see also: picked from the pages, so write a link of your own above this block -->
<!-- picked for 2026, quarter 4: turn 1 -->

_Related pages in this repository, picked automatically. Up to four show at a time, and they
change every three months._

[Repository home](https://github.com/tannergolden/.github)

- [Calling The Workflows](distribution/Calling-The-Workflows.md): How another repository on the
  account calls the universal workflows.
- [Documentation Upkeep](operations/Documentation-Upkeep.md): How the Documentation Upkeep workflow
  keeps the index, the related links...
- [Community Health Files](references/Community-Health-Files.md): Each default file this repository
  serves to the account's repositories.
- [Issue Status](operations/Issue-Status.md): How the Issue Status workflow keeps each issue's
  status label true as the pull...

<!-- end of generated block -->

---

<div align="center">

**How it works, kept beside the files that do the work.**

[↑ Back to Top](#top)

<br />

Built with ❤️ by [@tannergolden](https://github.com/tannergolden).

</div>
