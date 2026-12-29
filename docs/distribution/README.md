<!--
title: '🚚 DISTRIBUTION'
description: 'What the distribution folder holds, and every page in it. Read it to find how a change is checked and released, or before you add a page here.'
type: index
keywords: [distribution, releases, checks, folder index]
-->

<!-- markdownlint-disable MD041 -->

<div align="center">

# 🚚 DISTRIBUTION

<a name="top"></a>

**How what this repository holds is checked, released and taken up.**

_From a change to everyone who uses it._

</div>

---

## 📂 What Goes Here

- **How a change is checked** before it merges, and what to do when a check fails.
- **How it is released**, and how the version is chosen.
- **How others take it up**: setting it up, calling it, and moving to a later release.

What keeps running between changes goes in `operations/`.

---

## 🗂️ Pages

<!-- documentation index: written from the pages, so change a page and not this block -->

| Document                                                          | Covers                                                                                                                                                                                                                             |
| :---------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Baseline Checks](Baseline-Checks.md)                             | How the Baseline Checks workflow scans for credentials, lints the workflows and checks the hygiene of a repository                                                                                                                 |
| [Calling The Workflows](Calling-The-Workflows.md)                 | How another repository on the account calls the universal workflows                                                                                                                                                                |
| [Changing A Universal Workflow](Changing-A-Universal-Workflow.md) | How to change a universal workflow in this repository                                                                                                                                                                              |
| [CI Failure](CI-Failure.md)                                       | How the CI Failure workflow tracks a workflow failing on a long-lived branch in one issue                                                                                                                                          |
| [Content Checks](Content-Checks.md)                               | How the Content Checks workflow runs Prose lint, License check and Merge conflict on each pull request and push                                                                                                                    |
| [Dependency Review](Dependency-Review.md)                         | What the Dependency Review workflow checks on a pull request, what fails it, when it runs and what its run summary shows                                                                                                           |
| [Pull Request Checks](Pull-Request-Checks.md)                     | How the Pull Request Checks workflow judges each pull request                                                                                                                                                                      |
| [Pull Request Triage](Pull-Request-Triage.md)                     | How the Pull Request Triage workflow sizes and labels each pull request and notes the version each promotion or hotfix leads to                                                                                                    |
| [Release](Release.md)                                             | What the Release workflow checks on a pushed version tag, the GitHub release it drafts and how its notes are grouped, its outputs, and what its run summary shows                                                                  |
| [Versioning & Rollout](Versioning-&-Rollout.md)                   | What a release of this repository holds and what reaches every repository without one, how the breaking-change check catches a change that could break a caller, how a release is cut, and how each repository moves to it or back |

<!-- end of generated block -->

---

## 🔗 See Also

<!-- see also: picked from the pages, so write a link of your own above this block -->
<!-- picked for 2026, quarter 4: turn 1 -->

_Related pages in this repository, picked automatically. Up to four show at a time, and they
change every three months._

[Repository home](https://github.com/tannergolden/.github) · [Documentation index](../README.md)

- [Changing A Universal Workflow](Changing-A-Universal-Workflow.md): How to change a universal
  workflow in this repository.
- [Calling The Workflows](Calling-The-Workflows.md): How another repository on the account calls the
  universal workflows.
- [CI Failure](CI-Failure.md): How the CI Failure workflow tracks a workflow failing on a long-lived
  branch in one...
- [Release](Release.md): What the Release workflow checks on a pushed version tag, the GitHub
  release it drafts...

<!-- end of generated block -->

---

<div align="center">

**A change counts once it reaches the people who use it.**

[↑ Back to Top](#top)

<br />

Built with ❤️ by [@tannergolden](https://github.com/tannergolden).

</div>
