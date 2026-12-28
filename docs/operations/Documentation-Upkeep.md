<!--
title: '📇 DOCUMENTATION UPKEEP'
description: 'How the Documentation Upkeep workflow keeps the index and the related links in step with the pages: the lines each goes between, where each part comes from, the issue that links the pull request, and each warning. Read it before you add the index to a README, call the workflow or change it, or when an index or a link is wrong.'
type: reference
keywords: [documentation upkeep, documentation index, related links, see also, docs readme, generated index, weekly, folder readme, pull request link]
-->

<!-- markdownlint-disable MD041 -->

<div align="center">

# 📇 DOCUMENTATION UPKEEP

<a name="top"></a>

**Keeps the index and the related links in step with the pages, once a week.**

_You open each pull request with one link._

</div>

---

## 💡 What It Does

Documentation Upkeep, [`documentation-upkeep.yml`](../../.github/workflows/documentation-upkeep.yml),
reads every page under `docs/` on the default branch and brings up to date what follows from them.
It holds two jobs, and each runs
[`documentation-upkeep.py`](../../.github/scripts/documentation-upkeep.py) for its own part:

- **Documentation index** writes the index of `docs/` from what each page says of itself.
- **Related links** fills the See Also section of each page with the pages closest to it.

Neither writes to a long-lived branch or opens a pull request of its own. A pull request a workflow
opens needs a setting that also lets workflows approve pull requests, which
[Repository Settings][settings] keeps off, and its checks wait for a person. So each job leaves its
change on a branch, and one issue holds a link. You open the pull request with it, and its checks
run at once.

Of this repository's callers, only [⏰ Schedule](../../.github/workflows/.github-schedule.yml) calls
it. On its daily run both jobs do their work on Mondays, in UTC, and pass at once on other days, as
`waits for Monday`. So a page that changes often asks for one pull request a week, not one a day. A
caller whose cron names its days gets the work done in each of its runs. Start the caller by hand,
from the **Actions** tab, to have it sooner.

---

## 📝 Adding The Index

Put these two lines where the index goes, in `docs/README.md`:

```markdown
<!-- documentation index: written from the pages, so change a page and not this block -->
<!-- end of generated block -->
```

The next run fills in the block. Everything outside it stays yours, such as the introduction and a
table of where to start. The `README.md` of a folder below `docs/` can hold the two lines too, for
an index of that folder alone. A README without them is left as it is.

---

## 🗂️ Where Each Row Comes From

To change the index, change the page a row comes from. The next run writes over a change made
inside the block.

| In the index                       | Comes from                                                                                                                             |
| :--------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------- |
| A page's name                      | Its file name, with a space for each `-` and `_`                                                                                       |
| What it covers                     | Its `description:`, up to the first colon or full stop. Without one, the bold line under its title                                     |
| `Draft:`, `Accepted:` and the like | Its `status:`: `draft`, `deprecated` or `archived`, and on a decision `Proposed`, `Accepted`, `Rejected`, `Superseded` or `Deprecated` |
| A section's heading                | The emoji and the words in the `title:` of the folder's `README.md`, or 📁 and the folder's name                                       |
| A section's opening line           | The bold line under the title of the folder's `README.md`, and a link to it                                                            |
| The order                          | The alphabet, for the pages of a folder and for the folders                                                                            |

Only Markdown files count, and a link to a file elsewhere is not read. A folder with neither a page
nor a `README.md` gets no section.

---

## 🧲 Linking Related Pages

Where `docs/README.md` holds the index, Related links keeps the See Also section of every page under
`docs/`. It adds the section where a page has none, above the footer.

One line of links always shows, above the others: to the repository's own README, and to the index
of the page's folder or the nearest one above it. On a folder's `README.md` it links the index one
folder up.

Below it the job picks the pages closest to this one. A `README.md` gets them too, even where its
index lists the same pages, but is never picked itself:

- **A section shows up to four of them**, each with what its page covers.
- **A line under the heading** tells the reader that they are picked and change, the same on each
  page.
- **Each link fits on one line** on a computer's screen. A longer description is cut at a whole word
  and ends in three dots.
- **Every page that is close enough takes its turn** in them, a week at a time, however many there
  are, so a reader who comes back finds others. Each week mixes the closest with farther ones.
- **The closest page comes first.** Links between two pages count most, in either direction. Then
  come the words that both hold in their names, `keywords:`, descriptions and headings, where a rare
  word counts for more.
- **Close enough** usually means that one links the other, or that they share many telling words.
  A page with too few of those gets fewer links, or none, rather than one that does not help.

GitHub shows a page as it was committed, so the links change when the week's pull request merges.

The picked links go between two lines the job writes itself:

```markdown
<!-- see also: picked from the pages, so write a link of your own above this block -->
<!-- end of generated block -->
```

Leave the section to the job, so its links stay current.

- **One that must always show** goes above that block. It stays, comes first and counts toward the
  four.
- **No page links to one that does not hold**, by its `status:`: a draft, a page that is deprecated
  or archived, or a decision that is proposed, rejected or superseded.
- **A fill-in document**, of `type: template`, is neither changed nor linked.
- **A link to another repository** belongs in the text, since the job reads only this one.

---

## 🔧 The Jobs

Each job checks out the default branch and compares its part with what the pages say. What it does
next depends on what it finds:

- **There is nothing for it here**: it passes with a notice, as `none here`, and calls no API.
- **Everything is right**: it passes, as `up to date`. It closes its issue if that is open, and
  deletes its branch if no pull request uses it.
- **Something is out of date**: it offers the fresh one, as below, and passes, as `out of date`.

To offer a change, a job works through these steps:

1. **It looks for a pull request already open from its branch.** With one open, it changes nothing,
   as `waiting for its pull request`. The run after the merge writes any later change.
2. **It checks who made the branch's last commit.** When a person did, it warns and stops there, as
   `branch in use`, so nobody's work is lost.
3. **It puts its change on the branch**, in one commit on top of the default branch, made and signed
   off by `github-actions[bot]`. A branch that already holds the same commit stays.
4. **It opens or reopens its issue.** There is only ever one, found by its title and by the bot that
   opened it. Its link opens the pull request with the title and the description filled in, and the
   merge closes the issue.

| Job                 | Its branch                 | Its issue                              |
| :------------------ | :------------------------- | :------------------------------------- |
| Documentation index | `docs/documentation-index` | The documentation index is out of date |
| Related links       | `docs/related-links`       | Some See Also links are out of date    |

Each commit's title takes an emoji that none of the last hundred commits' titles holds, while one is
left. A page with neither a `description:` nor a bold line gets an empty row and a warning.

---

## 🎛️ Inputs & Outputs

<!-- generated by tests/doc_blocks.py from documentation-upkeep.yml: inputs -->

It takes no inputs.

<!-- end of generated block -->

<!-- generated by tests/doc_blocks.py from documentation-upkeep.yml: outputs -->

It sets no outputs.

<!-- end of generated block -->

---

## 🔐 Permissions

Each job asks only for what the table below shows, and the calling job grants the same. They call
the API with the run's own token.

<!-- generated by tests/doc_blocks.py from documentation-upkeep.yml: jobs -->

| Job                 | ID                    | Asks for                                                                                                                                                                                                               |
| :------------------ | :-------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Documentation index | `documentation-index` | `contents: write`: put the fresh index on a branch of its own<br />`issues: write`: keep the issue that links the pull request to open<br />`pull-requests: read`: find the pull request already open from that branch |
| Related links       | `related-links`       | `contents: write`: put the fresh links on a branch of its own<br />`issues: write`: keep the issue that links the pull request to open<br />`pull-requests: read`: find the pull request already open from that branch |

<!-- end of generated block -->

---

## 📞 Calling It

A repository calls it from its ⏰ Schedule caller, `schedule.yml`, at a release's version tag, as
[Pinning A Release][pinning] sets out. This is the calling job.

<!-- generated by tests/doc_blocks.py from documentation-upkeep.yml: calling-job -->

```yaml
jobs:
  documentation-upkeep:
    name: documentation-upkeep
    permissions:
      contents: write # put the fresh index on a branch of its own; put the fresh links on a branch of its own
      issues: write # keep the issue that links the pull request to open
      pull-requests: read # find the pull request already open from that branch
    uses: tannergolden/.github/.github/workflows/documentation-upkeep.yml@<version>
```

<!-- end of generated block -->

---

## 🧯 Troubleshooting

| The run says                                                             | Because                                                                            | Do this                                                                                  |
| :----------------------------------------------------------------------- | :--------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------- |
| `No README under docs/ holds the lines the index goes between.`          | No `README.md` under `docs/` holds the block                                       | Add the two lines, as [Adding The Index](#-adding-the-index) shows, or remove the caller |
| `<page> has no description, so its row says nothing.`                    | The page has neither a `description:` nor a bold line                              | Give the page a `description:`                                                           |
| `<readme> has the line that starts the index, but not '<line>' after it` | The block's last line is gone, so the job cannot tell where it ends. The job fails | Put the line back                                                                        |
| `docs/README.md does not hold the lines the index goes between, …`       | Related links works only where the index is kept                                   | Add the two lines to `docs/README.md`                                                    |
| `<page>: a See Also block starts, but …`                                 | The block's last line is gone. The job fails                                       | Put the line back                                                                        |
| `The branch <branch> ends in a commit this workflow did not make, …`     | A person committed to the job's branch                                             | Merge the branch through a pull request, or delete it                                    |
| `This repository has issues turned off, …`                               | The job has no issue to keep the link in                                           | Open the link from the run's summary, or turn issues on                                  |
| `<method> <path>: <answer>`                                              | A call to GitHub failed. The job fails, and the summary says `could not finish`    | Read GitHub's answer and fix its cause. The next run finishes what this one left         |

---

## 🔗 See Also

- [Document Styling & Formatting][styling]: the metadata each page opens with.
- [Repository Settings][settings]: the setting that keeps workflows from opening pull requests.
- [Universal Workflows][universal]: how a repository calls and pins this workflow.
- [Callers](../references/Callers.md): which of this repository's callers run it, and what each
  grants.
- [Documentation](../README.md): every page about what this repository provides.

[styling]: https://github.com/tannergolden/standards/blob/HEAD/docs/technical/Document-Styling-&-Formatting.md
[settings]: https://github.com/tannergolden/standards/blob/HEAD/docs/operations/Repository-Settings.md
[universal]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md
[pinning]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md#pinning-a-release

---

<div align="center">

**Describe a page well, and the rest follows.**

[↑ Back to Top](#top)

<br />

Built with ❤️ by [@tannergolden](https://github.com/tannergolden).

</div>
