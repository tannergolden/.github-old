<!--
title: '📇 WEEKLY UPKEEP'
description: 'How the Weekly Upkeep workflow keeps the index, the related links, the License section of the README and the status notices in step with the pages, and finds links to other repositories that lead nowhere: the lines each part goes between, where it comes from, when the related links change, how to run it by hand, the issue that links the pull request, and each warning. Read it before you add the index to a README, call the workflow or change it, or when an index, a link or a notice is wrong.'
type: reference
keywords: [weekly upkeep, documentation index, related links, see also, license section, rights, docs readme, generated index, folder readme, status, draft, deprecated, archived, verified, broken links, repository links, pull request link]
-->

<!-- markdownlint-disable MD041 -->

<div align="center">

# 📇 WEEKLY UPKEEP

<a name="top"></a>

**Keeps the index, the links, the license and the notices up to date, once a week.**

_You open each pull request with one link._

</div>

---

## 💡 What It Does

Weekly Upkeep, [`weekly-upkeep.yml`](../../.github/workflows/weekly-upkeep.yml),
reads every page under `docs/` on the default branch and brings up to date what follows from them.
It holds five jobs, and each runs
[`weekly-upkeep.py`](../../.github/scripts/weekly-upkeep.py) for its own part:

- **Documentation index** writes the index of `docs/` from what each page says of itself.
- **Related links** fills the See Also section of each page with the pages closest to it, and
  shows others when you run it by hand.
- **License section** says in the root `README.md` what the repository's license allows.
- **Status notices** warns under a page's title when the page is a draft, old or no longer holds.
- **Repository links** lists the links to the owner's repositories that lead nowhere.

A job that works once a week goes here, and one that works every day goes in
[Daily Upkeep](Daily-Upkeep.md). One that a pull request, a push or an issue runs too has a workflow
of its own.

None writes to a long-lived branch or opens a pull request of its own. A pull request a workflow
opens needs a setting that also lets workflows approve pull requests, which
[Repository Settings][settings] keeps off, and its checks wait for a person. So each job leaves its
change on a branch, and one issue holds a link. You open the pull request with it, and its checks
run at once. Repository links changes nothing, and its issue is a list.

Of this repository's callers, only [⏰ Schedule](../../.github/workflows/.github-schedule.yml) calls
it. On its daily run the jobs do their work on Mondays, in UTC, and pass at once on other days, as
`waits for Monday`. So a page that changes often asks for one pull request a week, not one a day. A
caller whose cron names its days gets the work done in each of its runs. To have it sooner,
[start the caller by hand](#-running-it-by-hand).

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

Where `docs/README.md` holds the index, Related links keeps the See Also section of the root
`README.md` and every page under `docs/`. It adds the section where a page has none, above the
footer.

One line of links always shows, above the others: to the repository's home on GitHub, and to the
index of the page's folder or the nearest one above it. On a folder's `README.md` it links the index
one folder up. The root `README.md` is that home, so its line links the documentation index alone.

Below it the job picks the pages closest to this one. A `README.md` gets them too, even where its
index lists the same pages, but is never picked itself:

- **A section shows up to four of them**, each with what its page covers.
- **A line under the heading** tells the reader that they are picked, the same on each page.
- **Each link fits on one line** on a computer's screen. A longer description is cut at a whole word
  and ends in three dots.
- **Every page that is close enough takes its turn** in them, however many there are. Each turn
  mixes the closest with farther ones, and only [a run by hand](#-running-it-by-hand) moves on to the
  next.
- **The closest page comes first.** Links between two pages count most, in either direction. Then
  come the words that both hold in their names, `keywords:`, descriptions and headings, where a rare
  word counts for more.
- **Close enough** usually means that one links the other, or that they share many telling words.
  A page with too few of those gets fewer links, or none, rather than one that does not help.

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

## 🔄 When The Links Change

Under its first line, each block says which of the page's turns its links are. GitHub does not show
the line:

```markdown
<!-- turn 3: a run a person starts moves to the next -->
```

A scheduled run never moves to the next turn. It only keeps the links that show true:

| When                                                             | What happens to a page's links                                       |
| :--------------------------------------------------------------- | :------------------------------------------------------------------- |
| A person [starts the caller by hand](#-running-it-by-hand)       | The next turn shows, on every page that has more to show             |
| Any other run                                                    | They stay. A page added since fills a place that was empty           |
| A linked page is deleted, renamed or marked as one not to follow | The closest page not shown yet takes its place in the next run       |
| A linked page's `description:` changes                           | The words beside the link follow in the next run, and the link stays |
| A linked page changes so much that it is no longer close         | The link stays until the next turn                                   |
| No more pages are close enough than fit                          | They stay in every turn, until a page is added or changed            |

A page with twelve related pages shows them all in three turns, while none of them changes, and then
starts over. GitHub shows a page as it was committed, so readers see a turn once the job's pull
request merges.

---

## 🚀 Running It By Hand

Start it to move the related links on to their next turn, to have an index or a License section
now, or after a run that failed:

1. **Start the caller.** Open the **Actions** tab, select **⏰ Schedule**, then **Run workflow** on
   the default branch. The caller's other sweeps run too, and act only on what is due.
2. **Open the pull request.** Each job that has a change leaves an issue, named in the table under
   [The Jobs](#-the-jobs). Follow its link, then select **Create pull request**.
3. **Merge it** once its checks pass and the pages read well. The issue closes with it.

- **Open the pull request for the links before the next Monday.** The scheduled run moves no
  turn on, so it takes back an offer nobody opened. Start the caller again to have it back.
- **A second run before the merge changes nothing more.** Turns count from the default branch, so it
  offers the same links, or leaves an open pull request as it is.
- **On a computer**, the script writes the index and any links that are due straight to your files,
  as [Running One Locally](../references/Scripts.md#-running-one-locally) shows.
  It counts as a scheduled run, so it does not move the links on.

---

## 📜 Stating The License

License section says in the root `README.md` what the license at the root of the repository allows,
and follows it as it is added, changed or removed:

| The root holds                    | The section says                                                  |
| :-------------------------------- | :---------------------------------------------------------------- |
| No license file                   | What a reader may and may not do, and who to ask                  |
| A license GitHub names            | What a reader may do and must do, and what the license leaves out |
| Its own license, or several files | That the repository has its own license, with a link to each file |

A file counts as a license when its name starts with `LICENSE`, `LICENCE`, `UNLICENSE` or `COPYING`,
in any case. GitHub compares the whole text of the file, so a license with a clause of its own is
never taken for the standard one.

The job adds the section above See Also or the footer where a README has none, and writes it
between two lines:

```markdown
<!-- license: written from the license file, so change that file and not this block -->
<!-- end of generated block -->
```

- **A License section you wrote stays as it is.** To hand it over, put the two lines in place of its
  text.
- **The words come from GitHub's labels** for a license, such as `commercial-use`, and each label
  always reads the same. A label the job does not know shows in GitHub's own words.
- **The copyright line** is copied from an MIT, BSD or ISC license. Others hold no line of the
  owner's.
- **A private repository without a license** gets no word on viewing or forking, which GitHub's terms
  allow only in a public one.

The footers are not the job's to keep: the line beside the credit stays as a person wrote it.

---

## 🚥 Showing Where A Page Stands

A page's `status:` sits in its metadata, which GitHub does not show. Status notices puts what it
means under the title of each page of `docs/`, where a reader sees it first:

| The metadata says                                                         | The notice says                                                       |
| :------------------------------------------------------------------------ | :-------------------------------------------------------------------- |
| `status: draft`                                                           | The page is a draft, and does not apply yet                           |
| `status: deprecated`                                                      | The page is no longer to be followed                                  |
| `status: archived`                                                        | The page is kept as history, and may be out of date                   |
| `status: 'Proposed'` or `'Rejected'`, on a decision record                | The decision is not in force                                          |
| `verified:` with a day over three months ago, on a page of `type: record` | When the claims were last checked, and to check them before using one |

- **To drop a notice, change its cause**: the status, or the day in `verified:` once you have checked
  the claims again.
- **A decision that was superseded or deprecated gets none.** Its author says why in the record
  itself, as [Changing A Decision][decision] asks.
- **A fill-in document**, of `type: template`, gets none, since its metadata is for the copy.

The notice goes between two lines the job writes itself:

```markdown
<!-- status notice: written from the metadata above, so change that and not this block -->
<!-- end of generated block -->
```

---

## 🌉 Finding Links That Lead Nowhere

A pull request's checks follow the links inside a repository. A link to another one breaks later,
when a page there is moved, renamed or given another heading, and no check here sees it. Once a
week, Repository links follows each link that the repository's Markdown has to a repository of the
same owner, and keeps one issue that lists those that lead nowhere, laid out as a
[Documentation Report][workflow-issues]:

| The link goes to            | It leads nowhere when                                                         |
| :-------------------------- | :---------------------------------------------------------------------------- |
| A repository                | No public repository has that name                                            |
| A branch, a tag or a commit | The repository has none of that name. A topic branch's name counts as missing |
| A file or a folder          | Nothing is at that path                                                       |
| A heading of a page         | The page has no heading, or name, at that address                             |

- **You mend each link by hand**, since only a person knows where it should lead now. The issue
  names the closest heading, or the one file elsewhere with the same name, where there is one. The
  run after you mend the last link closes the issue.
- **A link can wait for a promotion.** The page or heading is on the repository's default branch, and
  not yet on the branch the link names, such as `Release`. The issue says so, and there is nothing to
  mend: the link leads there once that promotion merges.
- **An address in code, or with a placeholder** such as `<name>`, is an example, so it is not
  followed. Neither is a link to an issue, a pull request or another of GitHub's own pages.
- **In a private repository**, a link to a repository the run cannot read is passed over. It may be
  a private one, which the run's token cannot tell from one that does not exist.

---

## 🔧 The Jobs

Each job checks out the default branch and compares its part with what the pages say. What it does
next depends on what it finds:

- **There is nothing for it here**: it passes with a notice, as `none here`, and calls no API.
- **Everything is right**: it passes, as `up to date`. It closes its issue if that is open, and
  deletes its branch if no pull request uses it.
- **Something is out of date**: it offers the fresh one, as below, and passes, as `out of date`.
  Repository links lists what it found in its issue instead, and passes, as `<number> links to mend`.

To offer a change, a job works through these steps:

1. **It looks for a pull request already open from its branch.** With one open, it changes nothing,
   as `waiting for its pull request`. The run after the merge writes any later change.
2. **It checks who made the branch's last commit.** When a person did, it warns and stops there, as
   `branch in use`, so nobody's work is lost.
3. **It puts its change on the branch**, in one commit on top of the default branch, made and signed
   off by `github-actions[bot]`. A branch that already holds the same commit stays.
4. **It opens or reopens its issue.** There is only ever one, found by its title and by the bot that
   opened it. It reads as a [Documentation Report][workflow-issues], with its labels and its
   [type][types-fields], and a person who owns the repository is assigned it. It lists each file with
   the lines it gains and loses, says what brought that about and what it costs a reader, and shows
   the lines themselves, up to 20,000 characters of them. The fix is a link that opens the pull
   request with the title and the description filled in, and the merge closes the issue.

| Job                 | Its branch                 | Its issue                                                        |
| :------------------ | :------------------------- | :--------------------------------------------------------------- |
| Documentation index | `docs/documentation-index` | 📚 The index in `docs/` does not match its pages                 |
| Related links       | `docs/related-links`       | 📚 See Also links are out of date                                |
| License section     | `docs/license-section`     | 📚 The License section in `README.md` does not match the license |
| Status notices      | `docs/status-notices`      | 📚 Status notices in `docs/` do not match their pages            |
| Repository links    | None                       | 📚 Broken links to other repositories need a new target          |

Each commit's title takes an emoji that none of the last hundred commits' titles holds, while one is
left. A page with neither a `description:` nor a bold line gets an empty row and a warning.

---

## 🎛️ Inputs & Outputs

<!-- generated by tests/doc_blocks.py from weekly-upkeep.yml: inputs -->

It takes no inputs.

<!-- end of generated block -->

<!-- generated by tests/doc_blocks.py from weekly-upkeep.yml: outputs -->

It sets no outputs.

<!-- end of generated block -->

---

## 🔐 Permissions

Each job asks only for what the table below shows, and the calling job grants the same. They call
the API with the run's own token.

<!-- generated by tests/doc_blocks.py from weekly-upkeep.yml: jobs -->

| Job                 | ID                    | Asks for                                                                                                                                                                                                                 |
| :------------------ | :-------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Documentation index | `documentation-index` | `contents: write`: put the fresh index on a branch of its own<br />`issues: write`: keep the issue that links the pull request to open<br />`pull-requests: read`: find the pull request already open from that branch   |
| Related links       | `related-links`       | `contents: write`: put the fresh links on a branch of its own<br />`issues: write`: keep the issue that links the pull request to open<br />`pull-requests: read`: find the pull request already open from that branch   |
| License section     | `license-section`     | `contents: write`: put the fresh section on a branch of its own<br />`issues: write`: keep the issue that links the pull request to open<br />`pull-requests: read`: find the pull request already open from that branch |
| Status notices      | `status-notices`      | `contents: write`: put the fresh notices on a branch of its own<br />`issues: write`: keep the issue that links the pull request to open<br />`pull-requests: read`: find the pull request already open from that branch |
| Repository links    | `repository-links`    | `contents: read`: read each page<br />`issues: write`: keep the issue that lists the links to mend                                                                                                                       |

<!-- end of generated block -->

---

## 📞 Calling It

A repository calls it from its ⏰ Schedule caller, `schedule.yml`, at a release's version tag, as
[Pinning A Release][pinning] sets out. This is the calling job.

<!-- generated by tests/doc_blocks.py from weekly-upkeep.yml: calling-job -->

```yaml
jobs:
  weekly-upkeep:
    name: weekly-upkeep
    permissions:
      contents: write # put the fresh index on a branch of its own; put the fresh links on a branch of its own; put the fresh section on a branch of its own; put the fresh notices on a branch of its own
      issues: write # keep the issue that links the pull request to open; keep the issue that lists the links to mend
      pull-requests: read # find the pull request already open from that branch
    uses: tannergolden/.github/.github/workflows/weekly-upkeep.yml@<version>
```

<!-- end of generated block -->

---

## 🧯 Troubleshooting

| The run says                                                                 | Because                                                                                             | Do this                                                                                  |
| :--------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------- |
| `No README under docs/ holds the lines the index goes between.`              | No `README.md` under `docs/` holds the block                                                        | Add the two lines, as [Adding The Index](#-adding-the-index) shows, or remove the caller |
| `<page> has no description, so its row says nothing.`                        | The page has neither a `description:` nor a bold line                                               | Give the page a `description:`                                                           |
| `<readme> has the line that starts the index, but not '<line>' after it`     | The block's last line is gone, so the job cannot tell where it ends. The job fails                  | Put the line back                                                                        |
| `docs/README.md does not hold the lines the index goes between, …`           | Related links works only where the index is kept                                                    | Add the two lines to `docs/README.md`                                                    |
| `<page>: a See Also block starts, but …`                                     | The block's last line is gone. The job fails                                                        | Put the line back                                                                        |
| `A person keeps the License section of README.md, or there is no README.md.` | The section has no block, so the job leaves it alone                                                | Nothing, or put the block in place of its text                                           |
| `README.md has the line that starts the license, but no '<line>' after it`   | The block's last line is gone. The job fails                                                        | Put the line back                                                                        |
| `<page>: a status notice starts, but …`                                      | The notice's last line is gone. The job fails                                                       | Put the line back                                                                        |
| `<page>: it has no title for a status notice to go under`                    | The page has a status and no title. The job fails                                                   | Give the page its title                                                                  |
| `<number> links to other repositories lead nowhere.`                         | A page they lead to was moved, renamed or removed, or waits for a promotion                         | Mend each link the issue lists, but one that waits                                       |
| `The branch <branch> ends in a commit this workflow did not make, …`         | A person committed to the job's branch                                                              | Merge the branch through a pull request, or delete it                                    |
| `#<number> has no type, since GitHub did not take it: <answer>`              | A call to GitHub for the issue's [type][types-fields] failed. The issue is open, and the job passes | Read GitHub's answer, then set the type on the issue by hand                             |
| `This repository has issues turned off, …`                                   | The job has no issue to keep the link in                                                            | Open the link from the run's summary, or turn issues on                                  |
| `<method> <path>: <answer>`                                                  | A call to GitHub failed. The job fails, and the summary says `could not finish`                     | Read GitHub's answer and fix its cause. The next run finishes what this one left         |

---

## 🔗 See Also

<!-- see also: picked from the pages, so write a link of your own above this block -->
<!-- turn 1: a run a person starts moves to the next -->

_Related pages, picked automatically, up to four at a time._

[Repository home](https://github.com/tannergolden/.github) · [Operations index](README.md)

- [Issue & Discussion Forms](../references/Issue-&-Discussion-Forms.md): Each issue form, discussion
  category form and the vulnerability report...
- [Scripts](../references/Scripts.md): Each script in .github/scripts.
- [Labels](../references/Labels.md): Each shared label, with the form, workflow or script that sets,
  removes or reads it, on...
- [Changing A Universal Workflow](../distribution/Changing-A-Universal-Workflow.md): How to change a
  universal workflow in this repository.

<!-- end of generated block -->

[settings]: https://github.com/tannergolden/standards/blob/HEAD/docs/operations/Repository-Settings.md
[types-fields]: ../references/Issue-&-Discussion-Forms.md#-issue-types--fields
[workflow-issues]: ../references/Issue-&-Discussion-Forms.md#-issues-a-workflow-opens
[decision]: https://github.com/tannergolden/standards/blob/HEAD/docs/technical/Design-&-Architecture-Decisions.md#changing-a-decision
[pinning]: https://github.com/tannergolden/standards/blob/HEAD/docs/distribution/Universal-Workflows.md#pinning-a-release

---

<div align="center">

**Describe a page well, and the rest follows.**

[↑ Back to Top](#top)

<br />

Built with ❤️ by [@tannergolden](https://github.com/tannergolden).

</div>
